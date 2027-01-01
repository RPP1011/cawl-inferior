"""Execute bounded Python observations via an isolated local Docker image only."""
import ast
import json
import os
from pathlib import Path
import secrets
import select
import subprocess
from time import monotonic

IMAGE = "python@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7"
MODULES = {"bisect", "collections", "copy", "functools", "heapq", "itertools",
           "math", "operator", "re", "string", "typing", "fractions", "statistics"}
FORBIDDEN = {"breakpoint", "compile", "dir", "eval", "exec", "exit", "getattr", "globals",
             "help", "input", "locals", "open", "print", "quit", "setattr", "delattr", "vars"}


def validate(text, focus):
    if (not isinstance(text, str) or len(text.encode()) > 32768
            or not isinstance(focus, str) or not focus.isidentifier()):
        raise ValueError("Use a single small Python module and top-level function.")
    try:
        tree = ast.parse(text)
    except (SyntaxError, RecursionError, ValueError) as exc:
        raise ValueError("Invalid Python source.") from exc
    if sum(isinstance(n, ast.FunctionDef) and n.name == focus for n in tree.body) != 1:
        raise ValueError("Expected one top-level function.")
    for n in tree.body:
        if (isinstance(n, (ast.FunctionDef, ast.Import, ast.ImportFrom))
                or isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)):
            continue
        raise ValueError("Unsupported module statement.")
    for index, node in enumerate(ast.walk(tree)):
        if index >= 2000:
            raise ValueError("Too many syntax nodes.")
        if isinstance(node, ast.Import):
            if any(item.name not in MODULES for item in node.names):
                raise ValueError("Unsupported import.")
        if isinstance(node, ast.ImportFrom):
            if node.level or node.module not in MODULES or any(
                    a.name.startswith("_") or a.name == "*" for a in node.names):
                raise ValueError("Unsupported import.")
        if (isinstance(node, ast.Attribute) and node.attr.startswith("_")
                or isinstance(node, ast.Name) and (node.id in FORBIDDEN or node.id.startswith("__"))
                or isinstance(node, ast.FunctionDef) and node.decorator_list
                or isinstance(node, (ast.ClassDef, ast.AsyncFunctionDef, ast.Global))):
            raise ValueError("Unsupported syntax for execution.")


class Sandbox:
    """One container per search. Each fork gets just a function and a single call."""
    def __enter__(self):
        self.name = "cawl-trial-"+secrets.token_hex(12)
        worker = Path(__file__).with_name("_execution_worker.py").read_text()
        command = ["docker", "run", "--rm", "-i", "--name", self.name, "--pull=never",
                   "--network", "none", "--read-only", "--cap-drop", "ALL",
                   "--security-opt", "no-new-privileges", "--pids-limit", "16",
                   "--cpus", "1", "--memory", "192m", "--user", "65534:65534",
                   IMAGE, "python", "-ISBu", "-c", worker]
        try:
            self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, bufsize=0)
        except OSError as exc:
            raise ValueError("Docker required for execution.") from exc
        self.deadline = monotonic()+100
        return self

    def call(self, text, focus, case):
        validate(text, focus)
        # Deliberately drop the oracle, prior runs and any other context.
        payload = json.dumps(dict(text=text, focus=focus, args=case["args"],
                                  kwargs=case.get("kwargs", {})), allow_nan=False).encode()+b"\n"
        if len(payload) > 100000:
            raise ValueError("Call exceeds the sandbox limit.")
        reply = bytearray()
        try:
            pending = memoryview(payload)
            while pending:
                if not select.select([], [self.proc.stdin], [], max(0, self.deadline-monotonic()))[1]:
                    raise ValueError("Sandbox deadline reached.")
                pending = pending[os.write(self.proc.stdin.fileno(), pending[:4096]):]
            while not reply.endswith(b"\n"):
                if not select.select([self.proc.stdout], [], [], max(0, self.deadline-monotonic()))[0]:
                    raise ValueError("Sandbox deadline reached.")
                chunk = os.read(self.proc.stdout.fileno(), 65537)
                if not chunk or len(reply)+len(chunk) > 65537:
                    raise ValueError("No valid sandbox reply. Check Docker and the pinned image.")
                reply.extend(chunk)
            result = json.loads(reply)
        except (OSError, json.JSONDecodeError, RecursionError) as exc:
            raise ValueError("Sandbox transport failed.") from exc
        if (not isinstance(result, dict) or
                "error" not in result and not {"value","before","after","aliases","events","lines"} <= result.keys()):
            raise ValueError("Invalid sandbox reply.")
        return result

    def __exit__(self, *args):
        self.proc.stdin.close()
        self.proc.stdout.close()
        try:
            self.proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            try:
                subprocess.run(["docker", "kill", self.name], capture_output=True, timeout=10)
            finally:
                self.proc.kill()
                self.proc.wait()

