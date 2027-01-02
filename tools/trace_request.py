"""Trace selected decision points in a local JSONL session without modifying the rules."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from solve import Session


WATCH = {
    "rulelab.interpreter": {"interpret"}, "rulelab.execution": {"query", "mutate"},
    "rulelab.planner": {"bind", "relation", "synthesize", "interpret", "resolve"},
    "rulelab.language.reading": {"bind", "resolve", "classify", "choose"},
    "rulelab.language.records": {"ground", "decide"},
    "rulelab.language.primitives": {"evaluate"},
    "rulelab.language.proposals": {"propose"},
    "tool_calls": {"plan", "_select"}, "tool_intent": {"infer"},
    "chat": {"record"}, "workbench": {"solve"}, "rulelab.unified": {"solve"},
    "rulelab.notebook": {"predict"}, "language": {"query"}, "scene": {"resolve"},
    "spatial": {"ask", "bind", "walk", "direction"},
}


def trace(session, request):
    events = []

    def observe(frame, event, result):
        if event != "return":
            return
        module = frame.f_globals.get("__name__")
        code = frame.f_code
        if code.co_name not in WATCH.get(module, ()):
            return
        value = "empty" if result is None or result == [] else "returned"
        if module=="rulelab.language.reading" and code.co_name=="bind" and result:
            value = result.route
        if module=="rulelab.language.proposals" and isinstance(result, tuple):
            value = result[1]
        if module == "language" and result:
            value = result[0]
        events.append(dict(function=f"{module}.{code.co_name}", line=frame.f_lineno, outcome=value))

    previous = sys.getprofile()
    try:
        sys.setprofile(observe)
        response = session.submit(request)
    finally:
        sys.setprofile(previous)
    return {"plan": session.last_plan, "response": response, "returns": events}


if __name__ == "__main__":
    session = Session()
    for line in sys.stdin:
        try:
            print(json.dumps(trace(session, json.loads(line)), ensure_ascii=False, allow_nan=False), flush=True)
        except (ValueError, KeyError, AttributeError, TypeError, IndexError, ArithmeticError, RecursionError) as exc:
            print(json.dumps(dict(error=str(exc))), flush=True)
