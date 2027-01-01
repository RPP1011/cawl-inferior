"""Post-run audit only. Check evidence, estimates and agreement with operator declarations."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from benchmark_scope import MODES, CUTS, bind, key_of, log, representations, tasks
from action_scope import pattern


def unique_index(path,names):
    result={}
    for line in path.read_text().splitlines():
        record=json.loads(line)
        key=names(record)
        assert key not in result
        result[key]=record
    return result


def check_estimate(pred,model,before,history):
    proof=pred.get("assumptions",[])
    if not proof:
        return False
    assert {p["fact"] for p in proof}==set(pred["uncertain"])
    for p in proof:
        witness=p["witness"]
        assert witness==model["relevance"]["persistence"][p["pattern"]]
        assert p["pattern"] not in model["relevance"]["changed_patterns"]
        assert pattern(witness["fact"])==p["pattern"]
        for field,want in (("present",True),("absent",False)):
            row=history[witness[field]]
            assert row["action"]==model["action"]
            fact,=bind([witness["fact"]],row["arguments"])
            assert (fact in row["before"])==(fact in row["after"])==want
        assert (p["fact"] in before)==(p["fact"] in pred["after"])==p["present"]
    return True


def boundaries(raw,operators,facts,task,convert,models):
    """Compare learned rules on each distinct held-out grounded operator once."""
    oracle={op.name:op for op in task.operators}
    symbols={fact:i for i,fact in facts.items()}
    counts=Counter()
    for name in sorted({r["action"] for r in raw[256:]}):
        counts["distinct"]+=1
        call=convert(dict(action=name))
        model=models.get(call["action"])
        if (not model or model["status"]=="conflict" or
                not model["relevance"]["complete_successes"]):
            continue
        counts["with_success"]+=1
        op=oracle[operators[name]]
        def expected(labels):
            return set(convert(dict(action=name,before=[symbols[label] for label in labels]))["before"])
        def expand(labels):
            return bind(labels,call["arguments"])
        rules=model["rules"]
        upper=expand(model["candidates"])
        lower=expand(rules["requires"])
        real=expected(op.preconditions)
        adds=expand(rules["adds"])
        removes=expand(rules["removes"])
        actual_adds=expected(op.add_effects)
        actual_removes=expected(op.del_effects)
        writes=adds==actual_adds and removes==actual_removes
        promoted=model["status"]=="learned"
        counts.update(upper_exact=int(upper==real),required_exact=int(lower==real),
                      bracketed=int(lower<=real<=upper),writes_exact=int(writes),
                      spurious_write=int(bool((adds-actual_adds)|(removes-actual_removes))),
                      all_exact=int(upper==real and writes),
                      promoted=int(promoted),promoted_exact=int(promoted and lower==real and writes))
    return counts


def audit(folder):
    report=json.loads((folder/"scores.json").read_text())
    modes=(*MODES,"minimum") if report["task"]==16 else MODES
    assert sha256((folder/"log.jsonl").read_bytes()).hexdigest()==report["sha256"]
    logs=unique_index(folder/"log.jsonl",lambda r:(r["task"],r["ground"]["id"]))
    traces=unique_index(folder/"predictions.jsonl",lambda r:(r["task"],r["context"],r["id"]))
    learned=unique_index(folder/"models.jsonl",lambda r:(r["task"],r["context"],r["model"]["action"]))
    discovery={}
    cumulative={n:Counter() for n in CUTS}
    for key,task in tasks(first=report["task"],count=1):
        raw,facts,operators=log(key,task,symbols=True)
        _,convert=representations(facts,operators,True)
        for row in raw:
            assert logs.pop((key,row["id"]))==dict(task=key,ground=row,encoded=convert(row))
        for n in CUTS:
            history={r["id"]:convert(r) for r in raw[:n]}
            models={name:learned.pop((key,n,name))["model"] for name in {r["action"] for r in history.values()}}
            seen={key_of(r) for r in raw[:n]}
            known={r["action"] for r in raw[:n]}
            totals={mode:Counter() for mode in modes}
            for row in raw[256:]:
                target=convert(row)
                applicable="after" in target
                batch=traces.pop((key,n,row["id"]))["predictions"]
                assert set(batch)==set(modes)
                for mode,p in batch.items():
                    assert p["evidence"]==[i for i,r in history.items() if r["action"]==target["action"]]
                    decision=p["answer"] is applicable
                    answer=p["after"] if p["answer"] is True else p["answer"]
                    exact=answer==target.get("after",False)
                    repeated=key_of(row) in seen
                    unseen=row["action"] not in known
                    estimated=check_estimate(p,models.get(target["action"]),target["before"],history)
                    if estimated:
                        assert mode in ("learned","minimum") and batch["full"]["after"] is None
                    if mode=="minimum":
                        extra=p["status"]=="conditional"
                        if extra:
                            assert batch["learned"]["answer"] is None and p["answer"] is True
                            m=models[target["action"]]
                            reads=m["relevance"]["reads"]
                            assert set(p["requires"])==bind(reads["minimum"]["requires"],target["arguments"])
                            assert set(p["requires"])<=set(target["before"])
                            assert set(p["unverified"])==bind(reads["possible"],target["arguments"])-set(target["before"])
                            for rid in p["evidence"]:
                                r=history[rid]
                                if "after" not in r:
                                    assert bind(reads["minimum"]["requires"],r["arguments"])-set(r["before"])
                        else:
                            assert p==batch["learned"]
                        totals[mode].update(extra=int(extra),extra_rejected=int(extra and not applicable),
                                            extra_unfinished=int(extra and answer is None))
                    totals[mode].update(total=1,answered=int(p["answer"] is not None),correct=int(decision),
                        positive=int(applicable),predicted=int(answer is not None),exact=int(exact),
                        next_state=int(exact and applicable),lookup=int(repeated),
                        novel_exact=int(exact and not repeated),unseen_action=int(unseen),
                        unseen_action_exact=int(unseen and exact),conflicts=int(p["status"]=="conflict"),
                        errors=int(answer is not None and not exact),estimated=int(estimated),
                        estimated_exact=int(estimated and exact),decision_errors=int(not decision and p["answer"] is not None))
            assert totals==report["domains"][key][str(n)]
            if n==max(CUTS):
                discovery[key]=boundaries(raw,operators,facts,task,convert,models)
            for mode,count in totals.items():
                cumulative[n].update({(mode,k):v for k,v in count.items()})
    assert not logs and not traces and not learned
    for mode,by_size in report["totals"].items():
        for n,summary in by_size.items():
            assert summary=={k:v for (m,k),v in cumulative[int(n)].items() if m==mode}
    total=Counter()
    for counts in discovery.values():
        total.update(counts)
    return dict(context=max(CUTS),by_domain=discovery,total=total)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,sort_keys=True))
