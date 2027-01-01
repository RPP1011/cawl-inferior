"""Exercise both actual Harbor adapters on the same independent, disposable Python fixture."""
import asyncio
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from tools.causal_agent import MatchedAgent, InterventionAgent


class Fixture:
    def __enter__(self):
        self.id=subprocess.check_output(["docker","run","-d","--network=none","--cap-drop=ALL",
            "--pids-limit=24","--memory=128m","-w","/app","python:3.13-slim-bookworm",
            "sleep","120"],text=True).strip()
        return self

    def __exit__(self,*exc):
        subprocess.run(["docker","container","rm","-f",self.id],check=True,stdout=subprocess.DEVNULL)

    async def exec(self,command,timeout_sec=30):
        r=subprocess.run(["docker","exec",self.id,"sh","-c",command],capture_output=True,
                         text=True,timeout=timeout_sec)
        return SimpleNamespace(return_code=r.returncode,stdout=r.stdout)


async def main():
    data={}
    for cls in (MatchedAgent,InterventionAgent):
        with TemporaryDirectory() as folder,Fixture() as env:
            code="def fee(parts, rate):\n    return parts / rate\n"
            subprocess.run(["docker","exec","-i",env.id,"sh","-c","cat > fees.py"],input=code,text=True,check=True)
            issue="Repair fees.py.\nassert fee(8, 0) is None\nassert fee(6, 3) == 2"
            await cls(logs_dir=Path(folder)).run(issue,env,None)
            log=json.loads((Path(folder)/"cawl.json").read_text())
            hidden=await env.exec('python -B -c "from fees import fee; assert fee(21, 0) is None; assert fee(39, 3) == 13"')
            data[cls.name()]=dict(input_hash=log["survey"]["sha256"],status=log["status"],
                         route=log["repair"]["route"],calls=log["commands"],hidden_passed=hidden.return_code==0,
                         readback=log["repair"].get("readback"))
    if len({row["input_hash"] for row in data.values()})!=1:
        raise ValueError("Unpaired fixtures.")
    print(json.dumps(data,indent=2,sort_keys=True))


if __name__=="__main__":
    asyncio.run(main())
