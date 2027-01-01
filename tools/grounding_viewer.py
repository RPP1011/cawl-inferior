"""Render the saved trace and post-grading diagnostic checks as an offline page."""
import argparse
from html import escape
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def e(value):
    return escape(str(value))


def table(labels,rows):
    head = ''.join('<th>'+e(x)+'</th>' for x in labels)
    content = ''.join('<tr>'+''.join('<td>'+e(x)+'</td>' for x in row)+'</tr>' for row in rows)
    return '<div class="scroll"><table><thead><tr>'+head+'</tr></thead><tbody>'+content+'</tbody></table></div>'


def block(title,body):
    return '<details><summary>'+e(title)+'</summary>'+body+'</details>'


def calls(rows):
    return table(['Argument list','Expected','Observed','Match'],
                 [(v['args'],repr(v['expected']),v['error'] or repr(v['actual']),
                   'Yes' if v['passed'] else 'No') for v in rows])


def article(key,row,trace,note,probe):
    parts = [f'<div class="kicker">{e(key)} · {e(row["outcome"]).upper()}</div>',
             '<h2>'+e(row['function'] or 'Unparsed')+'</h2>']
    if note:
        parts.append(f'<div class="callout"><strong>{e(note[0])}</strong><br>{e(note[1])}</div>')
    parts.append(f'<p>{row["examples"]} parsed examples · {row["offers"]} expression offers · {e(row["location"])}</p>')
    if row['source']!='# abstained':
        parts.append('<h3>Submitted Python</h3><pre>'+e(row['source'])+'</pre>')
    else:
        parts.append('<p>No submission for the requested entry point.</p>')
    if probe.get('initial'):
        parts.append('<h3>Independent checks on the original answer</h3>'+calls(probe['initial'][:2]))
    if probe.get('alternative'):
        parts.append('<h3>Separate prompt experiment</h3><p>'+e(note[2])+'</p>')
        parts.append(f'<p>{probe["examples"]} examples parsed after the edit</p><pre>'+e(probe['alternative'])+'</pre>')
        if probe['retest']:
            for field,title in [('initial','Original'),('retest','Edited prompt')]:
                tests=probe[field]
                if tests:
                    parts.append(block(f'{title} · {sum(x["passed"] for x in tests)}/{len(tests)} checks passed',calls(tests)))
    parts.append('<h3>Frozen search trace</h3>')
    if trace.get('cases'):
        parts.append(block('Parsed examples',table(['Arguments','Expected'],trace['cases'])))
    if trace['leaders']:
        parts.append(block('Expression leaders in search order',
                     table(['Score','Example match','Expression'],
                           [(r['priority'],r['exact'] if trace['examples'] else 'Untested',r['body'])
                            for r in trace['leaders']])))
    if not trace['stages']:
        parts.append('<p class="sub">No world plan reached the verifier.</p>')
    for stage,info in trace['stages'].items():
        parts.append(block(f'{stage.title()} · {info["checked"]} checked · {info["exact"]} exact',
                     table(['Steps','Checks','Support'],[(r['steps'],r['checks'],r['support'])
                                     for r in info['plans']])))
    return ''.join(parts)


def render(root):
    load = lambda file: json.loads(file.read_text())
    notes = load(HERE.parent/'benchmarks/grounding/sample-notes.json')
    dataset = load(root/'failures.json')
    traces = load(root/'replay-he.json')
    checks = load(root/'checks-extended.json')
    if set(notes)!={k for group in dataset['sample'].values() for k in group}:
        raise ValueError('Wrong sample')
    buttons,articles = [],[]
    for key,row in sorted(dataset['misses'].items(),key=lambda p: (p[0] not in notes,int(p[0].split('/')[1]))):
        title = row['function'] or 'Unparsed'
        identity = key.split('/')[1]
        buttons.append(f'<button data-id="{identity}" data-group="{e(row["outcome"])}" data-focus="{int(key in notes)}">'
                       f'<small>{e(key)} · {e(row["outcome"])}</small>{e(title)}</button>')
        content = article(key,row,traces[key],notes.get(key),checks.get(key,{}))
        articles.append(f'<article id="case-{identity}" hidden>{content}</article>')
    css=(HERE/'growth_explorer.html').read_text().split('<style>')[1].split('</style>')[0]
    return ('''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cawl · HumanEval+ failure review</title><style>'''+css+'''
[hidden]{display:none!important}aside{top:16px}article{min-height:370px}
h2{margin-top:6px}small{letter-spacing:.1px}button:hover{background:#edf6f3}
article td:last-child{max-width:430px}.callout{line-height:1.6}
</style></head><body><main><header><div>
<div class="kicker">CAWL INFERIOR &nbsp; / &nbsp; HUMAN EVAL+ &nbsp; / &nbsp; 82b6991</div>
<h1>Where the search went wrong</h1>
<p>Explore 80 missed tasks. The 15 annotated cases include five from each outcome. Scores and operations come from the frozen replay. Counterexamples are separate checks written after grading.</p>
</div>'''+table(['Outcome','Tasks'],[('Failed base',38),('Base pass only',5),('Abstained',37)])+'''
</header><div class="layout"><aside>
<select id="filter" aria-label="Filter results">
<option value="focus">Annotated sample</option><option value="all">All misses</option>
<option value="failed base">Failed base</option><option value="base only">Base pass only</option>
<option value="abstain">Abstentions</option></select>
<input type="search" id="search" placeholder="Find an ID or function" aria-label="Find an ID or function">
<p class="sub" id="count"></p><div id="choices">'''+''.join(buttons)+'''</div></aside>
<div style="min-width:0"><p id="empty" hidden>No matching tasks.</p>'''+''.join(articles)+'''</div></div>
<footer class="sub">A 1 in a plan’s checks means it matched that public example. A 0 includes mismatches and evaluation errors. Expression scores rank candidates within a request. The extra checks illustrate failure modes and do not identify the evaluator’s private failing inputs.</footer>
</main><script>
const get=id=>document.getElementById(id), choices=[...get('choices').children];
function show(id){
 for(const b of choices){const chosen=id===b.dataset.id;
   b.setAttribute('aria-current',String(chosen));get('case-'+b.dataset.id).hidden=!chosen;}
 get('empty').hidden=Boolean(id);
}
function update(){
 const group=get('filter').value,q=get('search').value.toLowerCase();
 for(const b of choices)b.hidden=!(group==='all'||group===b.dataset.group||
     group==='focus'&&b.dataset.focus==='1')||!b.textContent.toLowerCase().includes(q);
 const list=choices.filter(b=>!b.hidden);
 get('count').textContent=list.length+' of 80 tasks';show(list[0]?.dataset.id);get('choices').scrollTop=0;
}
for(const b of choices)b.onclick=()=>{show(b.dataset.id);if(window.scrollY>230)window.scrollTo(0,185);};
get('search').oninput=update;get('filter').onchange=update;update();
</script></body></html>''')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('output',type=Path)
    args = p.parse_args()
    args.output.write_text(render(args.root))
