"""Grade one frozen prediction per problem using the packaged HumanEval+ check functions."""
import ast
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from base_data import rows

# This program is supplied as the entry point to an isolated container.
WORKER = r'''
import json,os,signal,sys,numpy,resource
def check(job):
    pid=os.fork()
    if pid==0:
        for fd in (0,1,2):
            os.close(fd)
        signal.alarm(5)
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        resource.setrlimit(resource.RLIMIT_AS,(512<<20,512<<20))
        student={}
        tests={}
        try:
            exec(job["check"],tests)
        except BaseException:
            os._exit(4)
        try:
            exec(job["source"],student)
            tests["check"](student[job["entry"]])
        except AssertionError:
            os._exit(2)
        except BaseException:
            os._exit(3)
        os._exit(0)
    status=os.waitpid(pid,0)[1]
    if os.WIFSIGNALED(status):
        return "timeout" if os.WTERMSIG(status)==signal.SIGALRM else "killed"
    return {0:"pass",2:"wrong",3:"exception",4:"test_setup_error"}.get(os.WEXITSTATUS(status),"crash")
for line in sys.stdin:
    print(check(json.loads(line)),flush=True)
'''


def grade(path,original=None):
    predictions=list(map(json.loads,path.read_text().splitlines()))
    tests=rows("humanevalplus",["entry_point","task_id","test"])
    if original:
        if sha256(original.read_bytes()).hexdigest()!="b796127e635a67f93fb35c04f4cb03cf06f38c8072ee7cee8833d7bee06979ef":
            raise ValueError("Unexpected original HumanEval archive.")
        with gzip.open(original,"rt") as stream:
            tests=list(map(json.loads,stream))
    jobs,grades=[],{}
    for pred,test in zip(predictions,tests,strict=True):
        key=pred["key"]
        if key!=test["task_id"] or key in grades:
            raise ValueError("Mismatched predictions.")
        try:
            valid=any(isinstance(n,ast.FunctionDef) and n.name==test["entry_point"]
                      for n in ast.parse(pred["answer"]).body)
        except (SyntaxError,ValueError):
            valid=False
        grades[key]="no_function"
        if valid:
            jobs.append(dict(key=key,source=pred["answer"],entry=test["entry_point"],check=test["test"]))
    assert len(grades)==164
    command=["docker","run","--pull=never","--rm","-i","--read-only","--network","none",
             "--pids-limit","16","--cpus","1","--memory","768m","--cap-drop","ALL",
             "--security-opt","no-new-privileges","-u","65534:65534",
             "cawl-plus:local","python","-IBu","-c",WORKER]
    out=subprocess.run(command,input="".join(json.dumps(j)+"\n" for j in jobs),text=True,
                       capture_output=True,timeout=900)
    if out.returncode:
        raise ValueError(out.stderr[-400:])
    for job,status in zip(jobs,out.stdout.splitlines(),strict=True):
        if status in ("test_setup_error","crash","killed"):
            raise ValueError("Grade infrastructure failure: "+job["key"])
        grades[job["key"]]=status
    return grades


if __name__=="__main__":
    grades=grade(Path(sys.argv[1]),Path(sys.argv[3]) if len(sys.argv)>3 else None)
    print(Counter(grades.values()))
    Path(sys.argv[2]).write_text(json.dumps(grades,indent=2)+"\n")
