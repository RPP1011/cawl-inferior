"""Translate file effects into bounded observations without retaining raw input files."""
from copy import deepcopy
import csv
import io
import json
from pathlib import PurePosixPath as Path

import workbench
from world_data import Table


def prepare(world, request):
    """Materialize an already grounded query, never arbitrary code from a tool."""
    if (set(request) - {"program", "output", "expect"} or "program" not in request
            or not isinstance(request.get("output"), str)):
        raise ValueError("Supply a program and a new /app output.")
    path = Path(request["output"])
    if (not path.is_relative_to("/app") or any(p.startswith(".") for p in path.parts)
            or len(str(path)) > 400 or path.suffix not in (".txt", ".json", ".py")):
        raise ValueError("Expected a new .txt, .json or .py file in /app.")
    expected = request.get("expect")
    if "expect" in request and expected is None:
        raise ValueError("A constraint needs a value.")
    result = world.compute(request["program"], expect=expected, python=path.suffix == ".py")
    return str(path), result


def materialize(result, fmt):
    if result["status"] not in ("computed", "passed"):
        raise ValueError("World program failed or lacks required evidence.")
    if fmt == "py":
        return result["python"]
    value = result["answer"]
    if fmt == "txt" and not isinstance(value, list):
        return str(value) + "\n"
    return json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n"


def records(path, content):
    """Recognize only flat, read-back outputs. Missing or oversized tables stay unavailable."""
    fmt = Path(path).suffix
    if fmt in (".csv", ".tsv"):
        reader = csv.reader(io.StringIO(content), delimiter="," if fmt == ".csv" else "\t", strict=True)
        headers = next(reader, [])
        if not headers or len(set(headers)) != len(headers):
            raise ValueError("Ambiguous table.")
        return [dict(zip(headers, map(workbench.scalar, row), strict=True)) for row in reader]
    if fmt == ".jsonl":
        rows = [json.loads(line) for line in content.splitlines()]
    elif fmt == ".json":
        obj = json.loads(content)
        rows = obj if isinstance(obj, list) else [obj]
    else:
        return None
    return [v if isinstance(v, dict) else {"value": v} for v in rows]


def commit(world, result, steps, content=None, computation=None, report=None):
    """Record one completed attempt. Distinguish a receipt, verified readback and a passed constraint."""
    trace = result["trace"]
    path = trace.get("output")
    origin = f"terminal/{world.revision + 1}"
    goal = dict(status=result["status"], calls=len(steps), rule=trace.get("rule"),
                output=path if path and len(path) <= 512 else None)
    if computation is not None:
        goal["constraint"] = computation["status"]
    tables = {"operations": Table.observe("operations", steps, origin),
              "output": None, "artifacts": None, "buckets": None}
    if content is not None:
        artifact = dict(path=goal["output"], bytes=len(content.encode()), verified=True)
        tables["artifacts"] = Table.observe("artifacts", [artifact], origin)
        if report:
            try:
                tables["buckets"] = Table.observe("buckets", report.buckets, origin)
            except ValueError:
                goal["buckets_unavailable"] = True
        try:
            rows = records(path, content)
            if rows is not None:
                tables["output"] = Table.observe("output", rows, origin)
        except (ValueError, TypeError, csv.Error, ArithmeticError, RecursionError):
            # Metadata still describes a real file even when it is outside the table grammar.
            goal["table_unavailable"] = True
    tables["goals"] = Table.observe("goals", [goal], origin)
    state = world.stage(tables=tables)
    state.terminal = dict(goal=goal, execution=deepcopy(computation),
                          report_plans=report.plans if tables["buckets"] else [],
                          constraints={"exclusive_create": True, "identical_readback": True},
                          observations={k: trace[k] for k in ("files", "rows", "matches", "ocr_chars") if k in trace})
    return state
