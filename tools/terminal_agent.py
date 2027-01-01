"""One-call and typed workflow Harbor adapters. Use only with trusted tasks in isolated Docker."""
import asyncio
import base64
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

from harbor.agents.base import BaseAgent

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from solve import Session
from file_workflow import LIMIT


SHELL = {"type": "function", "function": {
    "name": "run_command",
    "description": "Run a shell command in a Linux terminal and return the output.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                   "required": ["command"]}}}


class CawlAgent(BaseAgent):
    @staticmethod
    def name():
        return "cawl-inferior"

    def version(self):
        return "one-call-1"

    async def setup(self, environment):
        pass

    async def run(self, instruction, environment, context):
        session = Session()
        response = session.submit({"text": instruction, "tools": [SHELL]})
        report = {"source": response["source"], "commands": 0}
        if response.get("tool_calls"):
            call, = response["tool_calls"]
            if call["function"]["name"] != "run_command":
                raise ValueError("Unexpected tool.")
            command = json.loads(call["function"]["arguments"])["command"]
            result = await environment.exec(command=command, timeout_sec=60)
            report.update(commands=1, exit_code=result.return_code)
            final = session.submit({"role": "tool", "tool_call_id": call["id"],
                                    "content": (result.stdout or "")[:4096]})
            report["final_source"] = final["source"]
        (self.logs_dir / "cawl.json").write_text(json.dumps(report, indent=2))


HOST = Path(__file__).with_name("terminal_io.py").read_text()


def transcribe(encoded):
    """Optional host OCR for small, trusted PNG fixtures. Return only text."""
    raw = base64.b64decode(encoded, validate=True)
    if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) > 1024*1024:
        raise ValueError("Invalid image.")
    result = subprocess.run(["tesseract", "stdin", "stdout"], input=raw, timeout=10,
                            check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    return {"text": result.stdout.decode("utf8")}


async def observe(environment, name, args):
    request = json.dumps({"name": name, "arguments": args}, ensure_ascii=False)
    # A single shell-quoted argument carries the data to a fixed isolated Python program.
    command = shlex.join(["python3", "-I", "-S", "-c", HOST, request])
    if len(command.encode("utf8")) > 120000:
        return {"error": "Request exceeds the command size limit."}
    result = await environment.exec(command=command, timeout_sec=30)
    if result.return_code != 0:
        return {"error": f"Workspace command exited with status {result.return_code}."}
    try:
        reply = json.loads(result.stdout or "")
        if not isinstance(reply, dict) or set(reply) not in ({"content"}, {"error"}):
            raise ValueError("Unexpected host response.")
        if name == "read_image" and "content" in reply:
            reply["content"] = await asyncio.to_thread(transcribe, reply["content"])
        return reply
    except (OSError, TypeError, ValueError, subprocess.SubprocessError) as exc:
        return {"error": f"Observation failed ({type(exc).__name__})."}


class WorkflowAgent(BaseAgent):
    @staticmethod
    def name():
        return "cawl-workflow"

    def version(self):
        return "file-1"

    async def setup(self, environment):
        pass

    async def run(self, instruction, environment, context):
        session = Session()
        response = session.submit({"terminal": instruction})
        steps = []
        while response.get("tool_calls"):
            if len(steps) >= LIMIT:
                raise RuntimeError("Tool limit exceeded.")
            call, = response["tool_calls"]
            fn = call["function"]
            args = json.loads(fn["arguments"])
            reply = await observe(environment, fn["name"], args)
            step = {"tool": fn["name"], "ok": "content" in reply}
            if fn["name"] == "read_files":
                step["files"] = len(args["paths"])
            steps.append(step)
            response = session.submit({"role": "tool", "tool_call_id": call["id"], **reply})
        report = dict(response, steps=steps, commands=len(steps))
        (self.logs_dir / "cawl.json").write_text(json.dumps(report, indent=2))


# A fixed observation budget shared by both arms. No user or file text is
# interpolated as a shell command. The agent can only create files in /app.
SURVEY = """for d in /app /data; do
if test -d "$d" && ! test -L "$d"; then
find "$d" -maxdepth 4 -type f ! -path '*/.*' -print
fi
done | LC_ALL=C sort | head -n 32"""
PREVIEWS = HOST.split('if __name__==')[0].split('if __name__ ==')[0]+'''
previews={}
for name in json.loads(sys.argv[1]):
    base=PurePosixPath(name)
    if len(base.parts)<3 or base.parts[:2] not in (("/","app"),("/","data")):
        continue
    root=os.open("/"+base.parts[1],os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        raw=read(root,str(PurePosixPath(*base.parts[2:])),32768)
        if b"\\x00" not in raw:
            previews[name]=raw.decode("utf8")
    except (ValueError,OSError):
        pass
    finally:
        os.close(root)
print(json.dumps(previews))
'''


async def survey(environment):
    listed=await environment.exec(command=SURVEY,timeout_sec=20)
    if listed.return_code:
        raise RuntimeError("Could not inspect workspace.")
    terminal=listed.stdout or ""
    paths=[p for p in terminal.splitlines() if p.startswith(("/app/","/data/")) and len(p)<=400]
    preview=await environment.exec(command=shlex.join(["python3","-I","-S","-c",PREVIEWS,json.dumps(paths)]),
                                   timeout_sec=30)
    if preview.return_code:
        raise RuntimeError("Could not read previews.")
    return dict(terminal=terminal,files=json.loads(preview.stdout))


class SurveyAgent(WorkflowAgent):
    discover=False

    @staticmethod
    def name():
        return "cawl-survey"

    async def run(self,instruction,environment,context):
        from hashlib import sha256
        batch=await survey(environment)
        s=Session()
        info=dict(enabled=self.discover,files=len(batch["terminal"].splitlines()),previews=len(batch["files"]),
                  sha256=sha256(json.dumps(batch,sort_keys=True).encode()).hexdigest())
        if self.discover and (batch["terminal"] or batch["files"]):
            s.submit({"world":{"raw":batch}})
            for table in ("raw_entities","raw_relations","raw_patterns"):
                info[table]=len(s.world.tables[table].rows)
            info["kinds"]=sorted({r["kind"] for r in s.world.tables["raw_relations"].rows})
        response=s.submit({"terminal":instruction,"discover":self.discover})
        steps=[]
        while response.get("tool_calls"):
            if len(steps)+2>=LIMIT:
                raise RuntimeError("Tool limit exceeded.")
            call,=response["tool_calls"]
            fn=call["function"]
            reply=await observe(environment,fn["name"],json.loads(fn["arguments"]))
            steps.append(dict(tool=fn["name"],ok="content" in reply))
            response=s.submit({"role":"tool","tool_call_id":call["id"],**reply})
        report=dict(response,steps=steps,commands=len(steps)+2,survey=info)
        await self.finish_survey(s,environment,instruction,batch,report)
        (self.logs_dir/"cawl.json").write_text(json.dumps(report,indent=2))

    async def finish_survey(self,session,environment,instruction,batch,report):
        pass


class DiscoveryAgent(SurveyAgent):
    discover=True

    @staticmethod
    def name():
        return "cawl-discovery"
