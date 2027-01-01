"""Explicit terminal jobs. Cawl proposes a bounded chain of typed file operations."""
import ast
import csv
from pathlib import PurePosixPath as Path
import re

from file_reports import CountReport, extract_table
import workbench
import world_terminal
import compositional_code


LIMIT = 32
BATCH = 512*1024
STRING = {"type": "string"}
FIELDS = {
    "list_files": {"path": STRING},
    "read_files": {"paths": {"type": "array", "items": STRING}},
    "read_image": {"path": STRING},
    "create_file": {"path": STRING, "content": STRING},
}
PATH = re.compile(r"(?<![\w./-])(?:/app/[\w./-]+|[\w-]+\.(?:csv|tsv|jsonl?|txt|log|png|py)\b)")
WRITE = re.compile(r"\b(?:write|export|output|save|put|create|produce|store|generate)\b"
                   r"[^.!?/\n]{0,90}$", re.I)
EXAMPLE = re.compile(r"\(\s*(?:e\.g\.|for (?:example|instance)|such as)[^()\n]*\)", re.I)
NEGATIVE = re.compile(r"\b(?:don't|do not|never|avoid|without|no need to|must not|should not|"
                      r"explain how|show me how)\b", re.I)
HOW = re.compile(r"\bhow (?:to|can i|do i|i can|would i)\b[^.!?\n]*$", re.I)
# These narrow modifiers constrain content, leaving the file action intact.
QUALIFIER = re.compile(r"\b(?:without (?:spaces?|whitespace|commas?|punctuation|newlines?)|"
                       r"do not need to (?:track|sort|filter|count|include))\b", re.I)


def paths(text):
    """Classify file mentions before routing to content rules."""
    text = EXAMPLE.sub(" ", text)
    reads, writes = [], []
    last_write = None
    for m in PATH.finditer(text):
        prefix = text[:m.start()]
        if re.search(r"\b(?:e\.g\.|for example|such as|for instance)[,:]?\s*[\"'`]*$", prefix, re.I):
            continue
        raw = m[0].rstrip(".")
        path = Path(raw)
        if not path.is_absolute():
            path = Path("/app", path)
        if ".." in path.parts or any(p.startswith(".") for p in path.parts):
            raise ValueError("Paths must stay within the visible workspace.")
        verb = WRITE.search(prefix)
        if verb and HOW.search(prefix[:verb.start()]):
            raise ValueError("Expected an instruction, received a how-to question.")
        if last_write and text[last_write:m.start()].strip(" \t\n,`'\"").lower() in ("", "and", "or"):
            raise ValueError("Competing output paths.")
        last_write = None
        if verb and not re.search(r"\b(?:from|using|read|parse|inspect|process)\b", verb[0], re.I):
            writes.append(str(path))
            last_write = m.end()
        else:
            reads.append(str(path))
    writes = list(dict.fromkeys(writes))
    if len(writes) != 1 or NEGATIVE.search(QUALIFIER.sub("", text)):
        raise ValueError("Expected one explicit, unambiguous output path.")
    output, = writes
    return list(dict.fromkeys(p for p in reads if p != output)), output


def batches(files):
    batch, size = [], 0
    for path, n in sorted(files.items()):
        if type(n) is not int or not 0 <= n <= BATCH:
            raise ValueError("Input file exceeds the read budget.")
        if batch and (n+size > BATCH or len(batch) >= 64):
            yield batch
            batch, size = [], 0
        size += n
        batch.append(path)
    if batch:
        yield batch


def transform(task, inputs, fmt):
    """Use Cawl's ordinary table and Python rules, with no execution of generated text."""
    if not inputs and fmt == "py":
        source = compositional_code.synth(task) or workbench.python_task(task+"\nRaw code", [])
        if not source or not any(isinstance(n, ast.FunctionDef) for n in ast.parse(source).body):
            raise ValueError("No supported Python synthesis rule.")
        return source.rstrip()+"\n"
    if len(inputs) == 1 and fmt in ("csv", "tsv", "json", "jsonl"):
        table = workbench.rows_for(next(iter(inputs.values())), task)
        if table:
            value = workbench.process_table(*table, task, fmt)
            if value is not None:
                return value+"\n"
    raise ValueError("No supported transformation for these inputs.")


def observed_input(text,output,relations):
    """Resolve an omitted input only from unique, visible workspace evidence."""
    words=set(re.findall(r"\w+",text.replace(output,"").replace(Path(output).name,"").casefold()))
    by_path={}
    for row in relations:
        if row["kind"]=="path" and row["relation"]=="extension":
            name=row["subject"]
            if (name!=output and Path(name).is_relative_to("/app") and
                    not any(p.startswith(".") for p in Path(name).parts)):
                by_path[name]=set()
                if row["object"][1:].casefold() in words:
                    by_path[name].add(row["object"])
    for row in relations:
        if (row["origin"] in by_path and row["kind"] in ("record","column","induced")
                and row["relation"].casefold() in words):
            by_path[row["origin"]].add(row["relation"])
    votes={p:sorted(v) for p,v in by_path.items() if v}
    if not votes:
        return None
    best=max(map(len,votes.values()))
    winners=[p for p,v in votes.items() if len(v)==best]
    if len(winners)>1:
        raise ValueError("Several observed inputs fit the requested relation.")
    name,=winners
    return dict(path=name,evidence=votes[name])


def run(text, trace, prepared=None, relations=()):
    inputs, output = paths(text) if prepared is None else ([], prepared[0])
    fmt = Path(output).suffix[1:]
    if not inputs and relations and prepared is None and fmt in ("csv","tsv","json","jsonl"):
        hit=observed_input(text,output,relations)
        if hit:
            inputs=[hit["path"]]
            trace["inferred_input"]=hit
    trace.update(output=output, inputs=inputs)
    if fmt not in ("csv", "tsv", "json", "jsonl", "py", "txt"):
        raise ValueError("Unsupported output format.")
    if fmt in ("csv", "tsv", "json", "jsonl") and any(Path(p).suffix == ".py" for p in inputs):
        raise ValueError("Python input is not a data table.")
    manifests = {}
    if prepared is not None:
        trace["rule"] = "program"
        content = world_terminal.materialize(prepared[1], fmt)

    def listing(folder):
        if folder not in manifests:
            entries = yield "list_files", {"path": folder}
            if not isinstance(entries, dict) or len(entries) > 1024 or any(
                    not isinstance(k, str) or not k or "/" in k or k.startswith(".") for k in entries):
                raise ValueError("Invalid workspace listing.")
            manifests[folder] = entries
        return manifests[folder]

    destination = Path(output)
    if destination.name in (yield from listing(str(destination.parent))):
        raise ValueError("Output already exists.")
    if prepared is None:
        content = yield from transform_files(text, inputs, fmt, trace, listing)
    if not content or len(content.encode("utf8")) > 32768:
        raise ValueError("Expected nonempty output up to 32 KiB.")
    for m in re.finditer(r"\bwithout (?:spaces?|whitespace|commas?|punctuation|newlines?)\b[^.!?\n]*", text, re.I):
        restrictions = m[0].lower()
        for word, chars in (("space", " "), ("whitespace", r"\s"), ("comma", ","), ("newline", r"[\r\n]"),
                            ("punctuation", r"[^\w\s]")):
            if word in restrictions and re.search(chars, content):
                raise ValueError("Output violates a formatting constraint.")
    receipt = yield "create_file", {"path": output, "content": content}
    if receipt != {"bytes": len(content.encode("utf8"))}:
        raise ValueError("Missing write confirmation.")
    actual = yield "read_files", {"paths": [output]}
    if actual != {output: content}:
        raise ValueError("Written content differs on readback.")
    return output, content


def transform_files(text, inputs, fmt, trace, listing):
    files = {}
    for name in inputs:
        p = Path(name)
        entries = yield from listing(str(p.parent))
        if p.name not in entries:
            raise ValueError("Requested input is missing.")
        if entries[p.name] is None:
            children = yield from listing(name)
            for child, size in children.items():
                if size is not None and (not re.search(r"\blog files\b", text, re.I)
                                         or child.endswith(".log")):
                    files[str(p/child)] = size
        else:
            files[name] = entries[p.name]
    if inputs and not files:
        raise ValueError("No matching input files.")
    trace["files"] = len(files)
    if len(files) == 1 and next(iter(files)).endswith(".png"):
        observation = yield "read_image", {"path": next(iter(files))}
        if not isinstance(observation, dict) or not isinstance(observation.get("text"), str):
            raise ValueError("Expected an OCR transcript.")
        trace["ocr_chars"] = len(observation["text"])
        if fmt == "txt" and re.search(r"\b(?:transcribe|extract (?:the )?text)\b", text, re.I):
            content = observation["text"]
        else:
            raise ValueError("OCR available, but no supported operation on the transcript.")
    else:
        template = extract_table(text) if fmt in ("csv", "tsv") else None
        report = CountReport(text, template) if template and files else None
        if len(files) > 1 and not report:
            raise ValueError("No supported multi-file transformation.")
        payload = {}
        for group in batches(files):
            data = yield "read_files", {"paths": group}
            if not isinstance(data, dict) or set(data) != set(group):
                raise ValueError("The host returned a different input set.")
            for path in group:
                item = data[path]
                if not isinstance(item, str) or len(item.encode("utf8")) != files[path]:
                    raise ValueError("File size changed during the read.")
                if report:
                    report.add(path, item)
                else:
                    payload[path] = item
        if report:
            trace.update(rows=report.lines, matches=report.matches, rule="count", windows=list(report.windows))
            content = report.render(fmt)
            trace["_report"] = report
        else:
            trace.update(rule="workbench")
            content = transform(text, payload, fmt)
    return content


def advance(session, reply=None):
    job, trace, steps, computation = session.file_job
    content = None
    try:
        if reply:
            steps[-1]["status"] = "error" if "error" in reply else "returned"
        if reply and "error" in reply:
            raise ValueError(f"Host operation failed: {str(reply['error'])[:240]}")
        name, args = job.send(None if reply is None else reply["content"])
        if steps:
            steps[-1]["status"] = "accepted"
        if trace["calls"] >= LIMIT or (name == "create_file" and trace["calls"]+2 > LIMIT):
            raise ValueError("Operation budget exhausted.")
        fields = FIELDS[name]
        fn = {"type": "function", "function": {"name": name, "parameters": {
            "type": "object", "properties": fields, "required": list(fields)}}}
        trace["calls"] += 1
        request = session.tools.issue(fn, args)
        steps.append(dict(index=len(steps), op=name, status="pending",
                          call=request["tool_calls"][0]["id"], files=len(args.get("paths", []))))
        return request
    except StopIteration as done:
        path, content = done.value
        steps[-1]["status"] = "accepted"
        result = dict(source="terminal", answer=path, status="verified", trace=trace)
    except (ValueError, TypeError, SyntaxError, KeyError, IndexError, ArithmeticError, RecursionError, csv.Error) as exc:
        result = dict(source="terminal", answer=None, status="stopped", reason=str(exc), trace=trace)
    job.close()
    session.file_job = None
    report = trace.pop("_report", None)
    session.world = world_terminal.commit(session.world, result, steps, content, computation, report)
    return result


def start(session, text, *, discover=False):
    prepared = None
    if isinstance(text, dict):
        prepared = world_terminal.prepare(session.world, text)
        text = "Materialize world program."
    if not isinstance(text, str) or not text.strip() or len(text) > 10000:
        raise ValueError("Expected a short terminal instruction.")
    trace = {"calls": 0}
    links=session.world.tables.get("raw_relations") if discover and session.world.raw_batch else None
    relations=links.rows if links else ()
    if discover:
        trace["observed_relations"]=len(relations)
        if links and any(row["collection"]=="raw_relations" and (row["truncated"] or row["skipped_lines"])
                         for row in session.world.tables["raw_summary"].rows):
            # An unseen match can turn an apparent winner into a tie.
            trace["inference_skipped"]="Incomplete observation"
            relations=()
    session.file_job = run(text, trace, prepared, relations), trace, [], prepared[1] if prepared else None
    return advance(session)
