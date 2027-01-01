"""Audit task 14 after scoring. Compare full answers to simulator outcomes and local lookup."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

from benchmark_context import log, tasks, CUTS
from benchmark_context_roles import representations


def local_key(row):
    """Canonical name, roles and true local propositions. No outcomes or learner calls."""
    roles={v:"$"+k for k,v in row["arguments"].items()}
    local=[]
    for fact in row["before"]:
        predicate,*objects=fact.split()
        if all(o in roles for o in objects):
            local.append((predicate,*(roles[o] for o in objects)))
    return row["action"],tuple(sorted(local))


def outcome(row):
    return row.get("after",False)


def audit(folder):
    report=json.loads((folder/"scores.json").read_text())
    raw=(folder/"log.jsonl").read_bytes()
    assert sha256(raw).hexdigest()==report["sha256"]
    records=defaultdict(list)
    for line in raw.splitlines():
        row=json.loads(line)
        records[row.pop("task")].append(row)
    predictions={}
    for line in (folder/"predictions.jsonl").read_text().splitlines():
        p=json.loads(line)
        key=p["task"],p["mode"],p["context"],p["id"]
        assert key not in predictions
        predictions[key]=p["prediction"]
    totals={n:Counter() for n in CUTS}
    for domain,task in tasks(first=14,count=1):
        rows,facts,operators=log(domain,task,symbols=True)
        assert records.pop(domain)==rows
        # Translate fact IDs only. Both scoped arms use the same fact encoding.
        _,encode=representations(facts,operators,True)
        shared=list(map(encode,rows))
        targets=rows[256:]
        assert len(targets)==128
        for n in CUTS:
            seen={local_key(t) for t in shared[:n]}
            original={(t["action"],tuple(t["before"])):outcome(t) for t in rows[:n]}
            bindings={t["action"] for t in rows[:n]}
            unique={}
            for mode in ("ground","scoped","pooled"):
                counts=Counter()
                for idx,truth in enumerate(targets,256):
                    target=truth if mode=="ground" else shared[idx]
                    pred=predictions.pop((domain,mode,n,truth["id"]))
                    ground_key=truth["action"],tuple(truth["before"])
                    repeat=ground_key in original
                    assert pred["repeated"]==repeat
                    if repeat:
                        assert original[ground_key]==outcome(truth)
                    training=shared if mode=="pooled" else rows
                    expected=[r["id"] for r in training[:n] if r["action"]==training[idx]["action"]]
                    assert pred["evidence"]==expected
                    value=pred["after"] if pred["answer"] is True else pred["answer"]
                    success="after" in truth
                    exact=value==outcome(target)
                    unseen=truth["action"] not in bindings
                    counts.update(total=1,answered=int(pred["answer"] is not None),
                                  correct=int(pred["answer"] is success),positive=int(success),
                                  predicted=int(value is not None),exact=int(exact),
                                  next_state=int(exact and success),lookup=int(repeat),
                                  novel_exact=int(exact and not repeat),unseen_action=int(unseen),
                                  unseen_action_exact=int(unseen and exact),
                                  conflicts=int(pred["status"]=="conflict"))
                    if mode=="pooled":
                        fresh=local_key(target) not in seen
                        tags=["all"]
                        if fresh:
                            tags.append("new_local_input")
                        if unseen:
                            tags.append("new_binding")
                        for tag in tags:
                            totals[n].update({tag:1,tag+"_exact":int(exact),
                                              tag+"_positive":int(success),
                                              tag+"_next_state":int(exact and success)})
                        assert unique.setdefault(ground_key,exact)==exact
                assert dict(counts)==report["domains"][domain][mode][str(n)]
            totals[n].update(unique=len(unique),unique_exact=sum(unique.values()))
    assert not predictions and not records
    return totals


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,sort_keys=True))
