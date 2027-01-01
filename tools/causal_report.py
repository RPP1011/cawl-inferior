"""Make an offline report of the paired discovery and causal traces."""
from html import escape
import json
from pathlib import Path
import sys

from raw_report import HEAD, TAIL, rows
from causal_data import FOLDER

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from causal_edits import defaults


def read(name):
    return json.loads((FOLDER/(name+".json")).read_text())


def badge(n):
    return f'{n["success"]} / {n["total"]}'


def issue(row,pred,overlap,flags,grades,laws):
    key=row["instance_id"]
    if key!=pred["instance_id"] or key!=overlap["instance_id"] or key!=flags["instance_id"]:
        raise ValueError("Mismatched traces.")
    grade=grades.get(key)
    if bool(pred["model_patch"])!=bool(grade):
        raise ValueError("Grade mismatch.")
    verdict=("Solved" if grade["resolved"] else "Failed") if grade else "Abstained"
    data=row.get("causality",{})
    sites=data.get("sites",[])
    signal="Linked" if sites else "Syntax" if data.get("matched") else "No match" if data else "Existing rule"
    coverage=next((f"Top {k}" for k in (1,3,5) if overlap["top"+str(k)]),"Miss")
    status="Gained" if verdict=="Solved" else "Lost" if verdict=="Failed" else ""
    content=[f'<details data-verdict="{verdict}" data-change="{signal}"><summary><b>{escape(key)}</b>'
             f'<span>{signal}</span><span class="{status}">{verdict}</span></summary><section>',
             f'<p>Base <code>{row["base_commit"][:12]}</code> · {row["files"]} files · '
             f'<code>{escape(row["route"])}</code> · Reference overlap <b>{coverage}</b></p>']
    if grade:
        content.append('<h3>Same patch in both runs</h3><pre>'+escape(pred["model_patch"])+'</pre>')
        if grade["basis"]=="required_target_failure":
            content.append("<p>Full suite incomplete. A separate run on a copy of the patched checkout "
                           "failed the following required tests. No regression score is inferred.</p>")
            content.append('<pre>'+escape("\n".join(grade["target_repeat"]["failed"]))+'</pre>')
        else:
            content.append(f'<p>Live targets passed {badge(grade["FAIL_TO_PASS"])} · '
                           f'Regression tests passed {badge(grade["PASS_TO_PASS"])}</p>')
            if grade["failed_targets"]:
                content.append('<h3>Failed required tests</h3><pre>'+
                               escape("\n".join(grade["failed_targets"]))+'</pre>')
    if data:
        content.append(f'<p>{data["matched"]} matching expressions · {len(sites)} in named scopes · '
                       f'{data["assertions"]} accepted assertions · {len(data["checks"])} local checks</p>')
    if flags["standalone_assertion"]:
        content.append('<p>The report contains a Python assertion outside the supported replay format.</p>')
    content.append('<h3>Identical file rankings</h3><ol>')
    for path in row["ranked"]:
        content.append('<li><code>'+escape(path)+'</code></li>')
    content.append('</ol>')
    if sites:
        content.append('<h3>Possible sites</h3>')
    for s in sites:
        rule=laws[s["rule"]]
        local=escape(s["path"]+" · "+s["scope"]+" · line "+str(s["line"]))
        content.append(f'<div class="edge"><small>{local}</small><br><code>{escape(rule["before"])} → '
                       f'<b>{escape(rule["after"])}</b> · {escape(rule["condition"])}</code><br>'
                       f'<small>Bindings {escape(s["bindings"])} · {escape(s["status"].replace("_"," "))}</small></div>')
    content.append('</section></details>')
    return grade is None,not sites,key,"".join(content)


def render(folder):
    grades=read("swe-grades")
    loc=read("localization")["scores"]
    tb=read("terminal-grades")
    demo=read("example")
    rules=defaults()["causal_rules"].rows
    checks=read("controls")["arms"]
    stats=grades["per_arm"]
    full=sum(g["basis"]=="live" for g in grades["grades"].values())
    partial=stats["patches"]-full
    out=[HEAD.replace("From evidence to edits","Causal edits"),
         '<header>CAWL INFERIOR <span>CAUSAL EDITS &nbsp; / &nbsp; PAIRED CPU TRIAL</span></header>',
         '<h1>When can Cawl justify an edit?</h1>',
         f'<p class="lead">Both runs proposed the same {stats["patches"]} patches. Each resolved '
         f'{stats["resolved"]} of {stats["tasks"]} Live Verified issues and {tb["causal"]["solved"]} of '
         f'{tb["causal"]["tasks"]} Terminal-Bench tasks.</p>',
         f'<p>{full} patches have complete Live grades. {partial} have a failed required test '
         'on a separate copy with incomplete full-suite results. Terminal tasks used adapted environments.</p>',
         '<h2>How far the evidence reached</h2><p>The original repair rules ran first. The causal learner '
         'looked for a local expression it could change and a pair of assertions to test the change.</p>']
    for label,key in [("SWE-bench Live issues","tasks"),("Reached causal search","entered"),
                      ("Matching expression in shortlist","structural"),("Match in a named scope","linked"),
                      ("Local assertions replayed on any site","checked_issues")]:
        out.append(f'<div style="display:grid;grid-template-columns:2fr 2fr 3em;gap:8px;margin:9px 0">'
                   f'<span>{label}</span><div style="align-self:center;background:#dfe7e6">'
                   f'<div style="height:13px;background:#087366;width:{loc[key]/loc["tasks"]*100:.2f}%">'
                   f'</div></div><b style="text-align:right">{loc[key]}</b></div>')
    out.append('<p>Linked means a function name occurs in the issue or a traceback points into the function. '
               'This match alone provides no evidence that the operation caused the bug.</p>'
               '<h2>Terminal-Bench <small>Adapted local environments</small></h2>'
               '<div class="scroll"><table><tr><th>Task</th><th>Python files</th><th>Matches</th>'
               '<th>Checks passed<br>Off · On</th><th>Stopping point</th></tr>')
    for key,t in tb["causal"]["trials"].items():
        b=tb["baseline"]["trials"][key]
        out.append(f'<tr><td>{escape(key)}</td><td>{t["sources"]}</td><td>{t["matched"]}</td>'
                   f'<td>{b["passed"]}/{b["checks"]} · {t["passed"]}/{t["checks"]}</td>'
                   f'<td>{escape(t["reason"] or t["status"])}</td></tr>')
    out.append('</table></div><p>Neither agent changed the starting files. Three checks already passed.</p>'
               '<h2>Inside a successful transfer <small>Generated example</small></h2>'
               '<p>Cawl saw subtraction and four examples of the intended outputs. It tried the following '
               'changes using its edit grammar. Only one matched every example.</p>'
               '<div class="pair"><div><h3>Inputs and targets</h3><table><tr><th>a</th><th>b</th><th>Wanted</th></tr>')
    for e in demo["demonstration"]["examples"]:
        out.append(f'<tr><td>{e["inputs"]["a"]}</td><td>{e["inputs"]["b"]}</td><td>{e["expect"]}</td></tr>')
    out.append('</table></div><div><h3>Alternatives</h3><table><tr><th>Expression</th><th>Mismatches</th></tr>')
    for x in demo["causal_hypotheses"]:
        out.append(f'<tr><td><code>{escape(x["expression"])}</code></td><td>{x["failures"]}</td></tr>')
    out.append('</table></div></div><h3>Transfer to a different function</h3><pre>'+escape(demo["patch"])+
               '</pre><p>With inputs 40 and 6 the result changed from 34 to 46. With inputs 20 and 0 it stayed at 20. '
               'The second input being nonzero distinguished the changes in the observed cases.</p>'
               f'<p>On a separate synthetic set the default model verified {checks["default"]["verified"]}/40 '
               f'and the model given two extra demonstrations verified {checks["extended"]["verified"]}/40. '
               'These exercises were built around the available edit families. They measure transfer within those families.</p>'
               '<h2>Inspect every Live prediction</h2><p>Expand any row to see its files and possible edit sites. '
               'Submitted patches include their test evidence. Syntax indicates a match '
               'outside a scope named in the issue.</p>'
               '<div id="filters"><input id="search" type="search" aria-label="Search issues and files" '
               'placeholder="Search an issue, function or path"><select id="filter" aria-label="Filter issues">'
               '<option>All issues</option><option>Failed</option><option>Abstained</option>'
               '<option>Linked</option><option>Syntax</option><option>No match</option><option>Existing rule</option>'
               '</select><output id="count"></output></div>')
    streams=[rows(folder/name) for name in ("causal/trace.jsonl","causal/predictions.jsonl","overlap.jsonl","evidence.jsonl")]
    cases=[issue(*items,grades["grades"],{r["id"]:r for r in rules}) for items in zip(*streams,strict=True)]
    if len(cases)!=stats["tasks"]:
        raise ValueError("Incomplete report.")
    return "\n".join(out+[r[-1] for r in sorted(cases)]+[TAIL])


if __name__=="__main__":
    print(render(Path(sys.argv[1])))
