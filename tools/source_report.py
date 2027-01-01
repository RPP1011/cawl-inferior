"""Write a self-contained HTML view of a graded source trial, with no network calls."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path


HEADER = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cawl · Source traces</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:36px 5% 60px;max-width:1060px;
background:#f7f7f3;color:#152834;font:16px/1.55 system-ui,sans-serif}
h1{font-size:clamp(2rem,5vw,3rem);letter-spacing:-.04em;line-height:1.1;margin:12px 0}
h2{margin:32px 0 4px;letter-spacing:-.02em}h3{font-size:1rem;margin:18px 0 4px}
p{margin:5px 0 14px;max-width:74ch}small,b,a{color:#096557}
small{letter-spacing:.06em;text-transform:uppercase;font-weight:700}
details{border:1px solid #cbd6d4;border-radius:9px;background:white;margin:10px 0;overflow-wrap:anywhere}
summary{cursor:pointer;padding:14px 17px;font-weight:600}summary:hover{background:#edf6f1}
summary span{font-size:.9rem;font-weight:500;color:#485f69;margin-left:10px}
section{padding:0 17px 16px}code,pre{font:14px/1.6 ui-monospace,monospace}
pre{background:#122c35;color:#f9faf7;padding:14px;border-radius:6px;overflow:auto}
.add{color:#90efb9}.del{color:#ffbbae}ul,ol{margin:5px 0;padding-left:24px}
li{margin:5px 0}li span{color:#536471;font-size:.91em}
@media(max-width:680px){body{padding:18px 3%}summary span{display:block;margin:4px 0 0}}
</style><body><small>Cawl Inferior &nbsp; / &nbsp; SWE-bench Verified</small>
<h1>From source facts to patches</h1>
<p>Open a case to see the files Cawl ranked, the rows its queries selected and the exact
diff it proposed. Line numbers refer to the original file. Test results come from the
separate grader. An abstention means no patch went to the grader.</p>"""

GROUPS = {
    "fresh": ("Remaining Verified cases", "All Verified cases outside the original 26 source trials."),
    "lite": ("Disjoint Lite cases", "No shared issue ID or base revision with Verified."),
    "development": ("Development", "These issues informed the repair rules."),
    "transfer": ("Additional issues", "Selected by wording in the issue, with no matching diff pattern."),
    "diff": ("Issues with diff-like lines", "An issue can supply the replacement directly."),
}


def code(value):
    return "<code>" + escape(str(value)) + "</code>"


def query_html(query):
    plan = query["plan"]
    where = " and ".join(f"{field} {op} {value}" for field, op, value in plan["where"])
    main = code(f'{plan["from"]}.{plan["field"]} where {where}')
    hits = query["matches"]
    values = ", ".join(code(hit["at"].rsplit("#", 1)[1])+" → "+code(hit["value"]) for hit in hits)
    return (f'<li>{main}<br><span>{len(hits)} of {int(query["scanned"])} rows matched</span>'
            + ("<br>"+values if values else "") + "</li>")


def case_html(trace, patch, grade):
    status = "abstained" if grade["status"] == "empty" else grade["status"]
    info = [f'<summary>{escape(trace["instance_id"])} <span>{escape(trace["route"])}'
            f' · {escape(status)}</span></summary><section>']
    if "tests" in grade:
        for category, label in [("FAIL_TO_PASS", "Target tests passed"),
                                ("PASS_TO_PASS", "Regression tests passed")]:
            counts = grade["tests"][category]
            if sum(counts.values()):
                info.append(f'<b>{label} {counts["success"]}/{sum(counts.values())}</b> &nbsp; ')
    info.append(f'<h3>File ranking</h3>{int(trace["files"])} Python files available at '
                +code(trace["base_commit"][:12])+"<ol>")
    for row in trace["ranking"]:
        selected = " <b>Selected</b>" if row["path"] == trace.get("path") else ""
        info.append("<li>"+code(row["path"])+selected+" <span>· "+escape(row["terms"])+"</span></li>")
    info.append("</ol>")
    if trace["skipped"]:
        info.append("Could not parse "+code(", ".join(trace["skipped"])))
    if patch:
        info.append("<h3>Rule bindings</h3>"+code(trace["scope"])+"<br>")
        info.append(" · ".join(code(k+" = "+str(v)) for k,v in trace["bindings"].items()))
        info.append("<h3>World queries</h3><ol>")
        info.extend(query_html(query) for query in trace["queries"])
        info.append("</ol><h3>Proposed patch</h3><pre>")
        for line in patch.splitlines():
            css = {"+":"add", "-":"del"}.get(line[:1], "")
            info.append(f'<span class="{css}">{escape(line)}</span>'+"\n")
        info.append("</pre>")
    info.append(f'<h3>Rule attempts · {int(trace["candidates"])} distinct patches</h3><ul>')
    for name, count in trace["rules"].items():
        info.append(f'<li>{code(name)} · {int(count["files"])} files · {int(count["proposals"])} proposals'
                    f' · {int(count["errors"])} errors</li>')
    info.append("</ul></section></details>")
    return "".join(info)


def render(folder):
    def read(name):
        return [json.loads(line) for line in (folder/name).read_text().splitlines()]
    grades = json.loads((folder/"grades.json").read_text())["trials"]
    cases = []
    for trace, pred, grade in zip(read("trace.jsonl"), read("predictions.jsonl"), grades, strict=True):
        if not (trace["instance_id"] == pred["instance_id"] == grade["instance_id"]
                and trace["cohort"] == grade["cohort"] and trace["route"] == grade["rule"]
                and sha256(pred["model_patch"].encode()).hexdigest() == grade["patch_sha256"]
                and bool(pred["model_patch"]) == (grade["status"] != "empty")):
            raise ValueError("Inconsistent run files.")
        cases.append((trace, pred["model_patch"], grade))
    html = [HEADER]
    for group, (title, note) in GROUPS.items():
        rows = [case for case in cases if case[0]["cohort"] == group]
        if not rows:
            continue
        passed = sum(grade["status"] == "resolved" for _, _, grade in rows)
        html.append(f"<h2>{title} · {passed}/{len(rows)} resolved</h2><p>{note}</p>")
        for trace, patch, grade in sorted(rows, key=lambda row: not row[1]):
            html.append("<details"+(" open" if patch else "")+">"+case_html(trace, patch, grade))
    return "\n".join(html)+"</body></html>\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(render(args.directory), encoding="utf8")
