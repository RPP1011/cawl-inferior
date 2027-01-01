"""Render the recorded trial as a standalone, searchable offline report."""
from html import escape
import json
from pathlib import Path
import sys

BENCH=Path(__file__).resolve().parents[1]/"benchmarks/raw"


def read(name):
    return json.loads((BENCH/(name+".json")).read_text())


def rows(path):
    with path.open() as f:
        yield from map(json.loads,f)


def ratio(group):
    return f'{group["success"]}/{sum(group.values())}'


def trace(row,pred,grade,overlap):
    key=escape(row["instance_id"])
    data=row["discovery"]
    assert key==pred["instance_id"]==overlap["instance_id"]
    hits=overlap["hits"]
    diff=hits["discovery"]["top1"]-hits["baseline"]["top1"]
    mark={1:"Gained",0:"Unchanged",-1:"Lost"}[diff]
    verdict=("Solved" if grade["resolved"] else "Failed") if grade else "Abstained"
    parts=[f'<details data-change="{mark}" data-verdict="{verdict}"><summary><b>{key}</b>'
           f'<span class="{mark}">{mark}</span><span class="{verdict}">{verdict}</span></summary>',
           f'<section><p>Revision <code>{row["base_commit"][:12]}</code> · {row["files"]} files · '
           f'{data["patterns"]} patterns · {data["relations"]} relations · Rule <code>{escape(row["route"])}</code></p>']
    parts.append('<div class="pair">')
    for label,mode,paths in [("Baseline","baseline",data["previous"]),("Discovery","discovery",row["ranked"])]:
        coverage=next((f"Hit in top {k}" for k in (1,3,5) if hits[mode]["top"+str(k)]),"Miss in top 5")
        parts.append(f'<div><h3>{label} · {coverage}</h3><ol>')
        for path in paths:
            parts.append(f'<li><code>{escape(path)}</code></li>')
        parts.append('</ol></div>')
    parts.append('</div>')
    if grade:
        assert grade["rule"]==row["route"] and pred["model_patch"]
        parts.append(f'<h3>Identical patch in both runs</h3><pre>{escape(pred["model_patch"])}</pre>')
        for name,result in (("Patched",grade),("Unpatched",grade.get("unpatched"))):
            if result:
                parts.append(f'<p><b>{name}</b> · Targets {ratio(result["FAIL_TO_PASS"])} · '
                             f'Regressions {ratio(result["PASS_TO_PASS"])}</p>')
    parts.append('<h3>Evidence for the discovery shortlist</h3>')
    for r in row["ranking"]:
        path=r["path"]
        parts.append(f'<p><code>{escape(path)}</code> · {r["score"]-r["raw_bonus"]:.2f} '
                     f'+ {r["raw_bonus"]:.2f} = {r["score"]:.2f}</p>')
        for e in data["anchors"].get(path,[]):
            site="issue" if e["origin"]=="terminal" else e["origin"]
            parts.append('<div class="edge"><code>'+escape(e["subject"])+' → <b>'+escape(e["relation"])+
                         '</b> → '+escape(e["object"])+'</code><br><small>'+escape(e["kind"])+' · '+
                         escape(site)+f' line {e["line"]} · support {e["support"]}</small></div>')
    parts.append('</section></details>')
    return verdict!="Solved",verdict=="Abstained",not diff,key,"".join(parts)


def report(folder):
    result=read("swe-grades")
    totals=result["per_arm"]
    loc=read("localization")
    paired=loc["paired"]
    terminal=read("terminal")
    raw=terminal["discovery"]
    out=[HEAD,'<header>CAWL INFERIOR <span>RAW OBSERVATIONS &nbsp; / &nbsp; PAIRED CPU TRIAL</span></header>',
         '<h1>From evidence to edits</h1>',
         f'<p class="lead">Observation learning changed {paired["shortlist_changed"]} ordered file lists and '
         f'{paired["patch_changed"]} patches. Both runs solved {totals["solved"]} of {totals["tasks"]} SWE-bench '
         f'development issues and {raw["solved"]} of {raw["tasks"]} selected Terminal-Bench tasks.</p>',
         '<h2>SWE-bench <small>Development split</small></h2>',
         '<div class="scroll"><table><tr><th>Run</th><th>Top 1</th><th>Top 3</th><th>Top 5</th>'
         '<th>Patches</th><th>Solved</th></tr>']
    for arm in ("baseline","discovery"):
        s=loc["arms"][arm]
        out.append(f'<tr><td>{arm.title()}</td><td>{s["top1"]}</td><td>{s["top3"]}</td><td>{s["top5"]}</td>'
                   f'<td>{s["proposals"]}</td><td>{totals["solved"]}</td></tr>')
    out.append('</table></div><p>A hit means at least one reference file appeared within the cutoff. '
               f'Discovery gained {paired["top1_gains"]} first-place hits and lost {paired["top1_losses"]}. '
               'A follow-up replay without the learned template bonus reached '
               f'{read("ablation")["file_hits"]["no_templates"]["top1"]} first-place hits on these same issues. '
               'This replay only measured retrieval.</p>'
               '<p>Both runs used the same edit rules. Each distinct patch was graded once. Four used published '
               'image filesystems and SQLFluff used a local rebuild. We also checked each success without the patch.</p>'
               '<h2>Terminal-Bench <small>Five adapted environments</small></h2>'
               '<div class="scroll"><table><tr><th>Task</th><th>Relations</th><th>Checks passed<br>Off / On</th>'
               '<th>Discovery stopped because</th></tr>')
    for name,t in raw["trials"].items():
        other=terminal["baseline"]["trials"][name]
        out.append(f'<tr><td>{escape(name)}</td><td>{t["survey"].get("raw_relations",0)}</td>'
                   f'<td>{other["passed"]}/{other["checks"]} · {t["passed"]}/{t["checks"]}</td>'
                   f'<td>{escape(t["reason"])}</td></tr>')
    out.append('</table></div><p>Harbor ran the upstream checks in local Python 3.13 containers. Both agents '
               'received identical directory scans and text previews. Counts include path facts.</p>'
               '<h2>Inspect an issue</h2><p>Expand a row for the two rankings, evidence and any patch. '
               'Gained and lost refer to the first file. Each score shows the original score plus the bonus. '
               'Support counts observations, without measuring whether a match is relevant.</p>'
               '<div id="filters"><input id="search" type="search" placeholder="Search issues, files or symbols" '
               'aria-label="Search traces"><select id="filter" aria-label="Limit results"><option>All issues</option>'
               '<option>Solved</option><option>Failed</option><option>Abstained</option><option>Gained</option>'
               '<option>Lost</option><option>Unchanged</option></select><output id="count"></output></div>')
    cases=[]
    for row,pred,overlap in zip(rows(folder/"discovery/trace.jsonl"),
                                rows(folder/"discovery/predictions.jsonl"),rows(folder/"overlap.jsonl"),strict=True):
        cases.append(trace(row,pred,result["grades"].get(row["instance_id"]),overlap))
    if len(cases)!=totals["tasks"]:
        raise ValueError("Incomplete traces")
    return "\n".join(out+[case[-1] for case in sorted(cases)]+[TAIL])


HEAD="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cawl · From evidence to edits</title>
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui,sans-serif;margin:auto;max-width:1080px;
padding:3vw 4vw 8vw;color:#1c313f;background:#f8f9f8}header{display:flex;justify-content:space-between;
flex-wrap:wrap;font:bold 12px/2 monospace;letter-spacing:.11em;border-bottom:2px solid;padding-bottom:1em}
header span,.Gained,.Solved,.edge b{color:#006a59}h1,h2{font:normal clamp(38px,6vw,66px)/1.1 Georgia,serif;
letter-spacing:-.035em;margin:.7em 0 .4em}h2{font-size:32px;margin-top:1.4em}h3{font-size:15px;margin:1em 0 .4em}
.lead{font-size:20px;max-width:800px}p{max-width:82ch}small{font:14px system-ui;color:#425d6a;letter-spacing:0}
.scroll,pre{overflow:auto}table{border-collapse:collapse;width:100%;text-align:left;font-variant-numeric:tabular-nums}
td,th,summary{padding:12px;border-bottom:1px solid #d4ddde}td{background:white}th{background:#233f4d;
color:white;font:600 14px system-ui}#filters{display:flex;gap:10px;align-items:center;position:sticky;
top:0;padding:14px 0;background:#f8f9f8;flex-wrap:wrap}input,select{border:1px solid #9aaeb4;border-radius:5px;
background:white;color:inherit;padding:10px;font:inherit}input{flex:1;min-width:190px}details{background:white;
overflow-wrap:anywhere}summary{cursor:pointer;display:grid;grid-template-columns:1em 1fr 8em 7em;gap:8px}
summary:before{content:"+"}details[open]>summary:before{content:"−"}summary:hover,details[open]>summary{background:#e4efec}
.Lost,.Failed{color:#96391d}section{padding:2px 18px 20px}.pair{display:grid;grid-template-columns:1fr 1fr;
gap:16px}ol{padding-left:24px}code,pre{font-size:14px}pre{background:#173441;color:#f0fffc;padding:16px}
.edge{border-left:3px solid #a3cac3;padding:3px 12px;margin:6px 0}
@media(max-width:650px){.pair{display:block}summary{grid-template-columns:1em 1fr 1fr}
summary b{grid-column:2/-1}summary span:first-of-type{grid-column:2}td,th{padding:8px;font-size:14px}}
</style><body>"""
TAIL="""<script>
const search=document.getElementById('search'), filter=document.getElementById('filter');
const rows=Array.from(document.querySelectorAll('details'), el=>[el,el.textContent.toLowerCase()]);
function update(){
  const q=search.value.toLowerCase().trim(), f=filter.value;
  let n=0;
  for (const [el,text] of rows) {
    el.hidden=!(text.includes(q) && (f==='All issues'||el.dataset.verdict===f||el.dataset.change===f));
    if(!el.hidden) n++;
  }
  document.getElementById('count').textContent=n+' of '+rows.length;
}
search.oninput=filter.onchange=update;
update();
</script></body></html>"""


if __name__=="__main__":
    print(report(Path(sys.argv[1])))
