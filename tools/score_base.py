"""Audit released predictions and aggregate local runs of the nine benchmark families."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import mean
import sys

from sacrebleu.metrics import CHRF, BLEU

from base_choices import NAMES
from base_data import rows, ROOT
from base_text import flores,LANG,TAGS


def load(path):
    return [json.loads(l) for l in path.read_text().splitlines()]


def pct(n,d):
    return round(n*100/d,4)


def choices(folder):
    results={}
    for name in NAMES:
        predictions=load(folder/"choices"/(name+".jsonl"))
        correct=sum(x["prediction"]==x["gold"] for x in predictions)
        n=len(predictions)
        assert [x["row"] for x in predictions]==list(range(n))
        assert n==sum(1 for _ in rows(name))
        assert all(x["prediction"] is None or 0<=x["prediction"]<x["choices"] for x in predictions)
        counts=Counter(x["gold"] for x in predictions)
        results[name]=dict(n=n,correct=correct,accuracy=pct(correct,n),
                           uniform_pct=round(mean(100/x["choices"] for x in predictions),4),
                           constant_pct=pct(max(counts.values()),n),
                           routes=dict(Counter(x["route"] for x in predictions)))
    return results


def boxed(text):
    matches=list(re.finditer(r"\\(?:boxed|fbox)\s*\{",text))
    if not matches:
        return ""
    start=matches[-1].end()
    depth=1
    for i in range(start,len(text)):
        depth+=(text[i]=="{")-(text[i]=="}")
        if not depth:
            return text[start:i]
    return ""


def normalized(text):
    s=re.sub(r"\s+","",text).strip("$")
    s=s.replace("\\dfrac","\\frac").replace("\\tfrac","\\frac")
    s=s.replace("\\left","").replace("\\right","").replace("\\,","")
    return re.sub(r"^\\frac\{(-?\d+)\}\{(\d+)\}$",r"\1/\2",s)


def math_score(folder,tag):
    records=load(folder/"text"/(tag+".jsonl"))
    hits=[]
    missing=0
    for i,(r,target) in enumerate(zip(records,rows("math",["solution"]),strict=True)):
        assert r["key"]==i
        expected=normalized(boxed(target["solution"]))
        missing+=not expected
        answer=r["answer"].strip()
        value=boxed(answer) or answer
        if r["route"]=="arithmetic":
            value=value.rsplit("=",1)[-1]
        value=normalized(value)
        if expected and value==expected:
            hits.append(i)
    return dict(n=len(records),correct=len(hits),pct=pct(len(hits),len(records)),unparsed_references=missing,
                matching_rows=hits,routes=dict(Counter(r["route"] for r in records)))


def translations(folder):
    corpus=flores()
    chrf,bleu=CHRF(word_order=2),BLEU()
    scores={}
    for lang in list(LANG)[1:]:
        for style,src,dst in [("cf","eng",lang),("cf",lang,"eng"),("flores","eng",lang)]:
            name="_".join([style,src,dst])
            r=load(folder/"text"/(name+".jsonl"))
            ref=corpus[dst,"devtest"]
            assert [x["key"] for x in r]==list(range(len(ref)))
            pred=[x["answer"].partition("\n")[0].strip() for x in r]
            def words(text):
                return set(re.findall(r"\w+",text.casefold()))
            demo=" ".join(corpus[src,"dev"][:5]+corpus[dst,"dev"][:5])
            tags=TAGS if style=="cf" else LANG
            known=words(demo)|words(tags[src]+" "+tags[dst])
            vocabulary_overlap=sum(bool(words(line)) and words(line)<=known|words(sentence)
                                   for line,sentence in zip(pred,corpus[src,"devtest"]))
            scores[name]=dict(n=len(r),chrf_pp=round(chrf.corpus_score(pred,[ref]).score,5),
                              bleu=round(bleu.corpus_score(pred,[ref]).score,5),
                              all_words_in_prompt=vocabulary_overlap,
                              distinct=len(set(pred)),exact=sum(a==b for a,b in zip(pred,ref)),
                              routes=dict(Counter(x["route"] for x in r)))
    return scores


def ruler(folder):
    records=load(folder/"text/ruler.jsonl")
    results={}
    for i,(r,row) in enumerate(zip(records,rows("ruler",["task","outputs","metric_name","length"]),strict=True)):
        assert r["key"]==i
        data=results.setdefault(row["task"],dict(n=0,size=0,credit=0))
        data["n"]+=1
        data["size"]+=r["route"]=="size"
        pred="" if r["route"]=="size" else r["answer"].lower()
        matches=[x.lower() in pred for x in row["outputs"]]
        data["credit"]+=mean(matches) if row["metric_name"]=="string_match_all" else int(any(matches))
    return dict(n=len(records),size=sum(v["size"] for v in results.values()),
                pct=100*mean(v["credit"]/v["n"] for v in results.values()),
                min_chars=min(x["chars"] for x in records),max_chars=max(x["chars"] for x in records),
                tasks=results)


def human(folder):
    plus=json.loads((folder/"grades.json").read_text())
    base=json.loads((folder/"original.json").read_text())
    assert set(plus)==set(base) and len(plus)==164
    passed=[key for key,status in plus.items() if status==base[key]=="pass"]
    predictions=load(folder/"text/humanevalplus.jsonl")
    prior={k:v for v,k in (s.split() for s in (ROOT/"benchmarks/humaneval.sha256").read_text().splitlines())}
    overlap=sum(sha256(x["answer"].encode()).hexdigest()==prior[x["key"].split("/")[-1]] for x in predictions)
    return dict(n=len(plus),both=len(passed),pct=pct(len(passed),len(plus)),
                shared_old_output_hashes=overlap,original=dict(Counter(base.values())),plus=dict(Counter(plus.values())))


def score(folder):
    data=choices(folder)
    trans=translations(folder)
    result=dict(choices=data,flores=trans,human=human(folder),ruler=ruler(folder),
                math=math_score(folder,"math"),math_zero=math_score(folder,"math_zero"))
    def macro(prefix):
        return round(mean(r["accuracy"] for k,r in data.items() if k.startswith(prefix)),4)
    result["summary"]=dict(hellaswag=data["hellaswag"]["accuracy"],arc=macro("arc_"),
        mmlupro=data["mmlupro"]["accuracy"],boolq=data["boolq"]["accuracy"],
        math=result["math"]["pct"],humanevalplus=result["human"]["pct"],global_mmlu=macro("global_"),
        flores_chrf_pp=round(mean(r["chrf_pp"] for k,r in trans.items() if k.startswith("cf_eng_")),4),
        ruler=result["ruler"]["pct"])
    return result


if __name__=="__main__":
    result=score(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(result["summary"])
