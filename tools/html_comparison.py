"""Render closed, authored fixtures offline. Compare HTML, OCR and combined reasoning."""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from solve import Session

# (printed words, author-supplied names, font size). No semantic label appears
# on the screenshot. Hold the pixels fixed as the name assignment flips.
PAIRS = (
    (("Cloud","Lake"),("Export","Submit"),44),
    (("Bridge","Park"),("Archive","Restore"),38),
    (("Library","Garden"),("Confirm","Cancel"),32),
    (("Next","Back"),("Advance","Return"),24),
    (("April","October"),("Accept","Refuse"),16),
    (("Filter","Reset"),("Search","Clear"),10),
)
MODES = ('markup','pixels','both')
GROUPS = ('source_order','label','layout','grounded_layout')


def fixture(words,names,size,source,reverse,swap):
    order = (source,1-source)
    direction = "row-reverse" if reverse else "row"
    style = ('main{margin:60px;display:flex;justify-content:space-between;flex-direction:'
             +direction+'}button{color:#111;background:white;border:0;font:'
             +str(size)+'px Arial,sans-serif}')
    buttons = [f'<button aria-label="{names[i^swap]}">{words[i]}</button>' for i in order]
    html = '<main>'+' '.join(buttons)+'</main>'
    first = source^reverse
    queries = {
        'source_order':('Select text in html_nodes where tag = button',[words[i] for i in order]),
        'label':(f'Select label in html_nodes where tag = button and text = {words[0]}',[names[swap]]),
        'layout':(f'Is {words[0]} left of {words[1]}?', 'yes' if first==0 else 'no'),
        'grounded_layout':(f'Is {names[0]} left of {names[1]}?', 'yes' if first==swap else 'no'),
    }
    return html,style,queries


def predict(html,scene,queries,mode):
    s = Session()
    world = {}
    if mode!='markup':
        world['scene'] = scene
    if mode!='pixels':
        world['html'] = html
    s.submit({'world':world})
    # The same four questions in all three runs. No answers or coordinates
    # from the renderer reach the model.
    predictions = {}
    for key,(question,_) in queries.items():
        result = s.submit({'world':{'question':question}})
        predictions[key] = result["answer"]
        if key=='grounded_layout' and result["answer"] is not None and mode=='both':
            assert {p.split('/')[1] for p in result['evidence']}=={'html','instances'}
    # Separate extraction control using each reader's native table.
    visible = ('Select name from objects' if mode=='pixels' else
               'Select text from html_nodes where tag = button')
    names = s.submit({'world':{'question':visible}})['answer']
    predictions['words'] = sorted(x.casefold() for x in names) if names else None
    return predictions


def measure(pages):
    totals = {}
    for mode in MODES:
        stats = {}
        for group in GROUPS:
            tally = Counter()
            for row in pages:
                value = row['predictions'][mode][group]
                if value is None:
                    tally['abstain'] += 1
                elif value==row['queries'][group][1]:
                    tally['correct'] += 1
                else:
                    tally['wrong'] += 1
            stats[group] = {label:tally[label] for label in ('correct','wrong','abstain')}
        stats['printed_pair_recovered'] = sum(
            row['predictions'][mode]['words']==sorted(s.casefold() for s in row['queries']['source_order'][1])
            for row in pages)
        totals[mode] = stats
    paired = {}
    for mode in MODES:
        for change in ('reverse','swap'):
            key = 'grounded_layout'
            controls = []
            for row in pages:
                if row[change]:
                    continue
                other = next(x for x in pages if x[change] and all(
                    x[k]==row[k] for k in ('pair','source','reverse','swap') if k!=change))
                if change=='reverse' and (other['html']!=row['html'] or other['sha256']==row['sha256']):
                    raise ValueError("A layout change must leave the HTML fixed and change the image")
                if change=='swap' and other['sha256']!=row['sha256']:
                    raise ValueError("Changing an accessible label changed pixels")
                if row['queries'][key][1]==other['queries'][key][1]:
                    raise ValueError("Expected a counterfactual")
                controls.append(all(page['predictions'][mode][key]==page['queries'][key][1]
                                    for page in (row,other)))
            paired[mode+'_'+change] = [sum(controls),len(controls)]
    return dict(pages=len(pages),unique_images=len({p['sha256'] for p in pages}),
                results=totals,both_correct_on_pairs=paired)


def audit(folder):
    """Check frozen pixel hashes and replay from saved OCR with the standard library."""
    rows = json.loads((folder/'pages.json').read_text())
    trials = product(enumerate(PAIRS),range(2),range(2),range(2))
    for row,((index,pair),source,reverse,swap) in zip(rows,trials,strict=True):
        html,style,queries = fixture(*pair,source,reverse,swap)
        expected = dict(pair=index,source=source,reverse=reverse,swap=swap,html=html,
                        css=style,queries=json.loads(json.dumps(queries)))
        if any(row[k]!=v for k,v in expected.items()):
            raise ValueError("Changed fixtures or questions")
        digest = row['sha256']
        if (not isinstance(digest,str) or len(digest)!=64 or
                not all(c in '0123456789abcdef' for c in digest) or
                sha256((folder/(digest+'.png')).read_bytes()).hexdigest()!=digest):
            raise ValueError("Changed screenshot")
        if {mode:predict(html,row['scene'],queries,mode) for mode in MODES}!=row['predictions']:
            raise ValueError("Changed predictions")
    return measure(rows)


def benchmark(out):
    from playwright.sync_api import sync_playwright
    from diagram_readers import labels
    from vision import decode
    chromium = shutil.which('chromium')
    if not chromium:
        raise ValueError("Install Chromium on PATH.")
    pages = []
    if out:
        out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chromium,headless=True)
        page = browser.new_page(viewport=dict(width=800,height=230),java_script_enabled=False,
                                offline=True,device_scale_factor=1)
        page.route('**/*',lambda route:route.abort())
        for (index,pair),source,reverse,swap in product(enumerate(PAIRS),range(2),range(2),range(2)):
            html,style,queries = fixture(*pair,source,reverse,swap)
            # Simulate host CSS outside the fragment. The layout flag never
            # appears in markup passed to Cawl, even in the combined condition.
            page.set_content('<!doctype html><style>'+style+'</style>'+html)
            png = page.screenshot()
            digest = sha256(png).hexdigest()
            scene = labels(decode(png))
            predictions = {mode:predict(html,scene,queries,mode) for mode in MODES}
            if out:
                (out/(digest+'.png')).write_bytes(png)
            pages.append(dict(pair=index,source=source,reverse=reverse,swap=swap,html=html,css=style,
                              scene=scene,sha256=digest,queries=queries,predictions=predictions))
        versions = dict(chromium=browser.version,playwright=version('playwright'),
                        tesseract=subprocess.check_output(['tesseract','--version'],text=True).splitlines()[0])
        browser.close()
    if out:
        (out/'pages.json').write_text(json.dumps(pages,indent=2)+'\n')
    return dict(versions=versions,**measure(pages))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--audit',type=Path,help="Verify screenshots and replay stored OCR")
    mode.add_argument('--out',type=Path,help="Save PNGs, observations and all predictions")
    args = cli.parse_args()
    print(json.dumps(audit(args.audit) if args.audit else benchmark(args.out),indent=2))
