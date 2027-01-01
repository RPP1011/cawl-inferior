"""Pair two Harbor agents. Only use with trusted tasks inside isolated disposable containers."""
from hashlib import sha256
import json
from pathlib import PurePosixPath
import shlex

from tools.terminal_agent import SurveyAgent, HOST, LIMIT
from repository import admissible


# Use the original directory-descriptor utilities. Never interpolate source in a command.
REPLACE=HOST.partition('if __name__ == "__main__":')[0]+'''
import hashlib, secrets
path,digest,changes=json.loads(sys.argv[1])
p=relative(path)
if p.suffix!=".py":
    raise ValueError("Expected Python source.")
root=os.open("/app",os.O_DIRECTORY|os.O_NOFOLLOW)
parent=open_at(root,str(p.parent),os.O_DIRECTORY|os.O_RDONLY)
raw=read(parent,p.name,32768)
if hashlib.sha256(raw).hexdigest()!=digest:
    raise ValueError("The observed file changed.")
mode=os.stat(p.name,dir_fd=parent,follow_symlinks=False).st_mode
limit=len(raw)+1
for start,end,value in sorted(changes,reverse=True):
    if not 0<=start<=end<limit:
        raise ValueError("Overlapping changes.")
    raw=raw[:start]+value.encode()+raw[end:]
    limit=start
if len(raw)>32768:
    raise ValueError("Exceeded edit budget.")
compile(raw,path,"exec",dont_inherit=True)
tmp=".edit-"+secrets.token_hex(12)
fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,mode&0o777,dir_fd=parent)
with os.fdopen(fd,"wb") as f:
    f.write(raw)
os.replace(tmp,p.name,src_dir_fd=parent,dst_dir_fd=parent)
if read(root,path,32768)!=raw:
    raise ValueError("Readback mismatch.")
print(hashlib.sha256(raw).hexdigest())
'''


class MatchedAgent(SurveyAgent):
    discover=True
    causal=False

    @staticmethod
    def name():
        return "cawl-matched"

    async def finish_survey(self,session,environment,instruction,batch,report):
        info=report["repair"]={"enabled":self.causal}
        if report["status"]!="stopped" or any(s["tool"]=="create_file" for s in report["steps"]):
            info["route"]="workflow_already_acted"
            return
        sources={p[5:]:t for p,t in batch["files"].items() if p.startswith("/app/") and admissible(p[5:])}
        info["files"]=len(sources)
        if not sources:
            info["route"]="no_python_source"
            return
        result=session.submit({"repair":{"issue":instruction,"files":sources,
                                         "discover":True,"causal":self.causal}})
        trace=result["trace"]
        info.update(route=trace["route"],ranked=trace["ranked"],causality=trace.get("causality"))
        if not result["answer"] or report["commands"]>=LIMIT:
            return
        name=trace["path"]
        edits=trace["changes"]
        if (any(len(e["inserted"])>=240 or len(e["removed"])>=240 for e in edits)
                or PurePosixPath(name).is_absolute()):
            info["route"]="incomplete_edit"
            return
        original=sources[name].encode()
        changes=[(e["start"],e["end"],e["inserted"]) for e in edits]
        payload=json.dumps([name,sha256(original).hexdigest(),changes])
        command=shlex.join(["python3","-I","-S","-c",REPLACE,payload])
        reply=await environment.exec(command=command,timeout_sec=30)
        report["commands"]+=1
        report["steps"].append(dict(tool="replace_python",ok=reply.return_code==0))
        if reply.return_code:
            info["route"]="edit_rejected"
            return
        info.update(path=name,readback=reply.stdout.strip())
        report.update(status="edited",answer=name,reason=None)


class InterventionAgent(MatchedAgent):
    causal=True

    @staticmethod
    def name():
        return "cawl-intervention"
