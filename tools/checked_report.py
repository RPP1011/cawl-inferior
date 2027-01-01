"""Offline comparison of the two solvers and the evidence each candidate used."""
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys

from checked_data import OUT
from raw_report import HEAD,TAIL,rows


def pre(value):
    return '<pre>'+escape(value)+'</pre>'


def grade(label,record):
    if not record:
        return '<div><h3>'+label+'</h3><p>Abstained</p></div>'
    text='<div><h3>'+label+' · '+('Solved' if record["resolved"] else 'Failed')+'</h3>'
    text+=pre(record["patch"])
    for key,name in [("FAIL_TO_PASS","Required fixes"),("PASS_TO_PASS","Regressions")]:
        result=record[key]
        text+=f'<p>{name} passed {result["success"]:,}/{result["total"]:,}</p>'
    text+=pre("\n".join(record["targets"]))
    if "test_only" in record:
        text+='<p>Without this edit the required test failed in the same image.</p>'
    return text+'</div>'


def issue(folder,result,split):
    for path,digest in result["digests"].items():
        if sha256((folder/path).read_bytes()).hexdigest()!=digest:
            raise ValueError("Trace changed")
    for old,new in zip(rows(folder/"prior/trace.jsonl"),rows(folder/"checked/trace.jsonl"),strict=True):
        key=new["instance_id"]
        grades=result["grades"].get(key,{})
        data=new["decision"]
        edits=data["repair_hypotheses"]
        stage="Hypotheses" if edits else "Cases" if data["repair_cases"] else "No cases"
        tag='Gained' if grades.get('checked',{}).get('resolved') else 'Lost' if grades.get('prior',{}).get('resolved') else 'Unchanged'
        verdict="Solved" if tag=="Gained" else "Lost solve" if tag=="Lost" else "Patch withheld" if grades else "Abstained"
        body=[f'<details data-change="{split}" data-verdict="{stage}"><summary>'
              f'<b>{escape(key)}</b><span>{split}</span><span class="{tag}">{verdict}</span></summary><section>',
              f'<p>Base <code>{new["base_commit"][:12]}</code> · {new["files"]} admissible files · '
              f'{len(data["repair_frames"])} linked frames · {len(data["repair_cases"])} cases</p>',
              '<div class="pair">'+grade('Previous',grades.get("prior"))+grade('Checked',grades.get("checked"))+'</div>']
        if edits:
            body.append('<h3>Candidate edits</h3>')
        for e in edits:
            ref=e["id"]
            body.append('<div class="edge"><small>'+escape(e["path"]+' · '+e["scope"]+' · line '+str(e["line"]))+
                        '</small><br><code>'+escape(e["before"])+' → '+escape(e["after"])+'</code><br><b>'+
                        escape(e["status"].replace("_"," "))+'</b>')
            for link in data["repair_links"]:
                if link["hypothesis"]==ref:
                    body.append(' · '+escape(link["relation"].replace("_"," "))+' L'+str(link["issue_line"]))
            for check in data["repair_checks"]:
                if check["hypothesis"]==ref:
                    body.append('<br><small>Report L'+str(check["issue_line"])+' · '+escape(check["status"])+' · '+
                                escape(check["inputs"]+' with '+check.get("operand_after","")+' → '+check["after"])+'</small>')
            body.append('</div>')
        if not edits:
            body.append('<p>No edit reached the decision stage.</p>')
        for line in data["repair_frames"]:
            body.append('<p>Report L'+str(line["report_line"])+' · <code>'+escape(line["path"]+" · "+line["scope"])+'</code></p>')
        body.append('<h3>Identical source ranking</h3><ol>')
        body.extend('<li><code>'+escape(path)+'</code></li>' for path in old["ranked"])
        body.append('</ol></section></details>')
        yield (tag=="Unchanged",not bool(grades),not bool(edits),key,"".join(body))


def render(root):
    results=json.loads((OUT/"report.json").read_text())
    groups=[("final_demo","Replay"),("fresh","Fresh"),("followup","Follow-up")]
    out=[HEAD.replace("From evidence to edits","Checking edits").replace("</style>",
         ".pair>div{min-width:0}.edge{overflow-wrap:anywhere}details{scroll-margin-top:130px}</style>"),
         '<header>CAWL INFERIOR <span>SWE-BENCH LIVE &nbsp; / &nbsp; PAIRED REPAIR TRACES</span></header>',
         '<h1>Which edits survived the checks?</h1>',
         '<p class="lead">The checked solver fixed the familiar xarray failure. On 69 fresh issues it '
         'withheld both previous patches, including a correct Shapely repair.</p>',
         '<div class="scroll"><table><tr><th>Sample</th><th>Issues</th><th>Found a reference file<br>in top five</th>'
         '<th>Read cases<br>in report</th><th>Solved<br>Previous</th><th>Solved<br>Checked</th></tr>']
    items=[]
    for name,label in groups:
        t=results[name]["totals"]
        out.append('<tr><td>'+label+'</td>'+''.join('<td>'+str(t[k])+'</td>' for k in
                   ('tasks','top5','with_repair_cases','prior_solved','checked_solved'))+'</tr>')
        items.extend(issue(root/name,results[name],label))
    out.append('</table></div><p>The replay informed the design and is excluded from both fresh samples. '
               'The follow-up deliberately selected reports containing several assertions. '
               'Each column counts issues. Coverage alone does not establish correctness.</p>'
               '<h2>What changed?</h2><div class="pair">'
               '<div class="edge"><b>xarray · fixed on replay</b><p>A pair of calls showed where a static '
               'weight shape stopped working. Cawl aligned the weights to the runtime rank and passed '
               'the target and 6,210 listed regressions.</p></div>'
               '<div class="edge"><b>Shapely · lost on fresh data</b><p>The earlier edit corrected an ambiguous '
               'array truth test. The checked solver linked the constructor but could not replay its '
               'object setup and declined to edit.</p></div></div>'
               '<h2>Inspect the decisions</h2><p>Open a row for both patches, required tests, candidate edits '
               'and file rankings. L numbers refer to the report. A hypothesis can be rejected even if its '
               'syntax is valid.</p><div id="filters"><input id="search" type="search" '
               'aria-label="Search reports" placeholder="Search issue, symbol or file">'
               '<select id="filter" aria-label="Filter results"><option>All issues</option><option>Replay</option>'
               '<option>Fresh</option><option>Follow-up</option><option>Hypotheses</option><option>Cases</option>'
               '<option>No cases</option></select><output id="count"></output></div>')
    return "\n".join(out+[item[-1] for item in sorted(items)]+[TAIL])


if __name__=="__main__":
    print(render(Path(sys.argv[1])))
