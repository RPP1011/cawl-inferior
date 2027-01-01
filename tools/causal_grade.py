"""Run Live's evaluator on one frozen prediction in an isolated Docker environment."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from causal_swe import records, live, ARMS

FIELDS=["test_cmds","log_parser","FAIL_TO_PASS","PASS_TO_PASS","docker_image","rebuild_cmds","test_patch"]


def grade(folder,harness,key,arm,control,crane,*,submission=None):
    if submission is None:
        preds=records(folder,arm)
        pred,= [p for p,t in preds if p["instance_id"]==key and p["model_patch"]]
        row,=[r for r in live(FIELDS) if r["instance_id"]==key]
    else:
        pred,row=submission
        if pred["instance_id"]!=key or row["instance_id"]!=key or not pred["model_patch"]:
            raise ValueError("Mismatched submission")
    row["pred_patch"]="" if control else pred["model_patch"]
    output=folder/("controls" if control else "grades")/arm
    dest=output/key
    dest.mkdir(parents=True,exist_ok=True)
    if (dest/"report.json").exists():
        raise FileExistsError("Use a fresh directory for another grade.")
    sys.path[:0]=[str(harness),str(harness/"launch")]
    import docker
    from evaluation.evaluation import run_instance,SetupRuntime
    from launch.core.platforms.linux import LinuxRuntime
    (dest/"submitted.diff").write_text(row["pred_patch"])
    metadata=dict(instance_id=key,base=row["base_commit"],image=row["docker_image"],
                  patch_sha256=sha256(row["pred_patch"].encode()).hexdigest(),
                  test_sha256=sha256(row["test_patch"].encode()).hexdigest(),
                  evaluator=subprocess.check_output(["git","-C",harness,"rev-parse","HEAD"],text=True).strip())
    active=[]
    def start(image,instance_id,platform,command_timeout):
        if platform!="linux" or instance_id!=key or image!=row["docker_image"]:
            raise ValueError("Unexpected container spec.")
        client=docker.from_env(timeout=1200)
        # Stream a flattened published filesystem on space-limited Docker VFS.
        if crane:
            cli=[str(crane),"--platform","linux/amd64"]
            ref=image+"@"+subprocess.check_output(cli+["digest",image],text=True).strip()
            config=json.loads(subprocess.check_output(cli+["config",ref]))["config"]
            if config.get("Entrypoint") or config.get("User") not in ("","root",None):
                raise ValueError("Unsupported image config.")
            env=dict(e.split("=",1) for e in config["Env"])
            base="cawl-eval-empty:pilot"
        else:
            obj=client.images.pull(image,platform="linux/amd64")
            ref=obj.attrs["RepoDigests"][0]
            env={}
            base=ref
        metadata["ref"]=ref
        print("Preparing",ref,flush=True)
        container=client.containers.create(base,command="/bin/bash",working_dir="/testbed",
            tty=True,stdin_open=True,network_mode="none",environment={**env,"TERM":"xterm-mono"},
            cpu_quota=400000,mem_limit="8g",volumes={str(Path.cwd()/"tmp"):{"bind":"/mnt_tmp","mode":"rw"}})
        active.append(container)
        if crane:
            with subprocess.Popen(cli+["export",ref,"-"],stdout=subprocess.PIPE) as stream:
                cp=subprocess.run(["docker","cp","-",container.id+":/"],stdin=stream.stdout)
                stream.stdout.close()
                if stream.wait() or cp.returncode:
                    raise ValueError("Incomplete image export.")
        container.start()
        print("Started",container.short_id,flush=True)
        runtime=LinuxRuntime(container,command_timeout=command_timeout)
        original=runtime.apply_patch
        def checked(diff,verbose=False):
            if control and not diff:
                return True
            if not original(diff,verbose=True):
                raise ValueError("Patch was not cleanly applied.")
            return True
        runtime.apply_patch=checked
        cleanup=runtime.cleanup
        runtime.cleanup=lambda:cleanup(prune_dangling=False)
        return runtime

    original=Path.cwd()
    with TemporaryDirectory() as tmp:
        os.chdir(tmp)
        Path("tmp").mkdir()
        try:
            with patch.object(SetupRuntime,"from_launch_image",start):
                result=run_instance(row,"linux",str(output),overwrite=True)
        finally:
            os.chdir(original)
            for c in active:
                try:
                    c.remove(force=True)
                except docker.errors.NotFound:
                    pass
    statuses=json.loads((dest/"status.json").read_text())
    from evaluation.evaluation import resolve_test_case
    metadata["missing"]={k:sum(resolve_test_case(t,statuses) is None for t in row[k])
                         for k in ("FAIL_TO_PASS","PASS_TO_PASS")}
    metadata["log_sha256"]=sha256((dest/"post_patch_log.txt").read_bytes()).hexdigest()
    (dest/"grade.json").write_text(json.dumps(metadata,indent=2))
    print(key,"control" if control else arm,result["resolved"],metadata["missing"],
          {k:{s:len(ts) for s,ts in result[k].items()} for k in metadata["missing"]})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("harness",type=Path)
    cli.add_argument("key")
    cli.add_argument("--arm",choices=ARMS,default="causal")
    cli.add_argument("--control",action="store_true")
    cli.add_argument("--crane",type=Path)
    a=cli.parse_args()
    grade(a.folder.resolve(),a.harness.resolve(),a.key,a.arm,a.control,a.crane and a.crane.resolve())
