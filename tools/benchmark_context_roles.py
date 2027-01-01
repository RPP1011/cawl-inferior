"""Replay a new passive log with and without parameter sharing and object scope."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from benchmark_context import log, forecast, score, tasks, CUTS, SIZE


def representations(facts, operators, pool):
    # Only the display labels on calls and facts are visible here.
    # Group (v,a,b,a) separately from (v,a,b,c). Never infer parameter
    # equivalence from outcomes, goals or operator declarations.
    objects,predicates,verbs={},{},{}
    def obj(s):
        return objects.setdefault(s,f"o{len(objects)}")
    pretty={}
    for atom,description in facts.items():
        symbol,*parts=description.strip("()").split()
        predicate=predicates.setdefault(symbol,f"f{len(predicates)}")
        pretty[atom]=" ".join([predicate,*map(obj,parts)])
    bindings,schemas={},{}
    for name,description in operators.items():
        symbol,*parts=description.strip("()").split()
        unique=list(dict.fromkeys(parts))
        pattern=tuple(unique.index(v) for v in parts)
        group=verbs.setdefault((symbol,pattern),f"v{len(verbs)}") if pool else name
        args={f"k{i}":obj(v) for i,v in enumerate(unique)}
        params=[{"name":k,"from":"keys","field":k} for k in args]
        schemas[group]=dict(scope="arguments",parameters=params)
        bindings[name]=(group,args)

    def convert(row):
        group,args=bindings[row["action"]]
        out=dict(row,action=group,arguments=args)
        for field in ("before","after"):
            if field in row:
                out[field]=sorted(pretty[p] for p in row[field])
        return out
    return schemas,convert


def key_of(row):
    return row["action"],tuple(row["before"])


def run(folder):
    folder.mkdir(parents=True,exist_ok=False)
    modes=("ground","scoped","pooled")
    totals={mode:{n:Counter() for n in CUTS} for mode in modes}
    domains={}
    digest=sha256()
    with (folder/"log.jsonl").open("w") as stream,(folder/"predictions.jsonl").open("w") as output:
        for key,task in tasks(first=14,count=1):
            raw,facts,operators=log(key,task,symbols=True)
            targets=raw[max(CUTS):]
            for r in raw:
                line=json.dumps(dict(task=key,**r),sort_keys=True)+"\n"
                stream.write(line)
                digest.update(line.encode())
            domains[key]={}
            for mode in modes:
                if mode=="ground":
                    schemas,convert=None,lambda r:r
                else:
                    schemas,convert=representations(facts,operators,mode=="pooled")
                # Strip the target outcomes before any prediction or encoding.
                queries=[convert(dict(action=t["action"],before=t["before"])) for t in targets]
                counts=domains[key][mode]={}
                for cutoff in CUTS:
                    history=[convert(r) for r in raw[:cutoff]]
                    seen={key_of(r):r["id"] for r in raw[:cutoff]}
                    known={r["action"] for r in raw[:cutoff]}
                    guesses=list(forecast(history,queries,schemas))
                    assert len(guesses)==SIZE
                    counter=counts[cutoff]=Counter()
                    for row,guess in zip(targets,guesses,strict=True):
                        assert all(int(i[1:])<cutoff for i in guess["evidence"])
                        ref=seen.get(key_of(row))
                        guess.update(repeated=ref is not None,lookup=ref)
                        result=score(convert(row),guess)
                        unseen=row["action"] not in known
                        result.update(unseen_action=int(unseen),unseen_action_exact=int(unseen and result["exact"]))
                        counter.update(result)
                        print(json.dumps(dict(task=key,mode=mode,id=row["id"],context=cutoff,
                                              prediction=guess,score=result),sort_keys=True),file=output)
                    totals[mode][cutoff].update(counter)
                print(key,mode,counts[max(CUTS)]["exact"],flush=True)
    report=dict(sha256=digest.hexdigest(),domains=domains,totals=totals)
    (folder/"scores.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    for mode in totals:
        print(mode,dict(totals[mode][max(CUTS)]))


if __name__=="__main__":
    run(Path(sys.argv[1]))
