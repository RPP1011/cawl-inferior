"""Minimal one-call Harbor adapter. Use only with trusted tasks in isolated Docker."""
import json
from pathlib import Path
import sys

from harbor.agents.base import BaseAgent

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from solve import Session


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
