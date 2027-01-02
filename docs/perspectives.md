# Whose observation supports an answer?

[Input examples](../benchmarks/perspectives/examples.json) · [Results](../benchmarks/perspectives/report.json) · [Regression tests](../tests/test_perspectives.py)

Run `python3 -BS tools/trace_request.py` with the following lines.

```jsonl
{"world":{"facts":"I see three apples. You see two apples. I think you see six apples.","collection":"perspectives"}}
{"text":"How many apples do you see?"}
{"text":"How many apples do I think you see?"}
{"text":"How many apples are there?"}
{"world":{"facts":"There are four apples.","question":"How many apples are there?"}}
```

The first line creates a view of the reports in the session. An ordinary text question can also supply these statements for one turn only.

| Predicate | Agent | Believer | Item | Quantity |
|---|---|---|---|---:|
| observes | speaker | | apple | 3 |
| observes | listener | | apple | 2 |
| observes | listener | speaker | apple | 6 |

The second line selects the listener's direct observation and returns 2. The third asks for the speaker's belief about the listener and returns 6. The fourth returns no answer. The union of the two direct observations contains at least 3 and at most 5 distinct apples. It could include shared apples, and it could omit apples neither observer saw. The final line supplies an explicit count of 4. It leaves the individual reports intact.

## What RuleLab learned in the first version

The [follow-up experiment](contrastive-roles.md) describes the current learner. This section records the baseline at `f5e424e`.

The existing [rewrite learner](../src/rulelab/rewrite.py) induces subject and predicate order from [short labeled examples](../src/rulelab/language/perspective.json). The same learned order accepts new subjects and verbs. The session notebook supports aliases for known roles. The existing relation grammar identifies quantity requests. For example, this temporary lesson binds a new verb and a new quantity request in one turn.

```jsonl
{"context":{"teach":[["spot","see"],["tav","size"]]},"text":"I spot four violas. You spot nine violas. Tav violas do you spot?"}
```

[Scope binding](../src/rulelab/language/perspective.py) restricts which reports may provide evidence. [Record programs](../src/rulelab/language/inventory.py) filter on agent, predicate and believer before summing a quantity. Flow evaluates positional queries and computes overlap bounds from separate record totals. [Narrative queries](../src/rulelab/language/events.py) replay the selected location events. Answers pass the [existing replay check](language-derivations.md). The role annotation has no answer template or benchmark identifier.

Some semantics are supplied by the developer. The predicate vocabulary, speaker and listener conventions, one level of belief, inventory and location syntax, and the bounds on a union are explicit. The grammar does not discover those semantics unaided. Repeated inventory reports stay separate, with no inference about whether one updates another. A count for a particular report assumes the listed groups describe that inventory. An unqualified existence question requires an explicit count to establish the physical total.

## What changed in evaluation

We froze the engine at `abc2426`. A later fix for unrelated reports in one session (`49bee78`) left all trial results unchanged. After the first freeze we wrote 33 questions grouped into 12 scenarios. These are hand-authored probes of the new behavior, with shared language patterns and repeated questions about the same facts. Two questions supply temporary vocabulary lessons. The sample is too small and targeted to estimate general language accuracy.

| Run | Correct direct answers out of 28 | Correct uncertainty responses out of 5 | Overall |
|---|---:|---:|---:|
| Prior engine `f1f8580` | 1 | 3 | 4/33 |
| New engine | 24 | 5 | 29/33 |
| New engine with only the role grammar's induced operators disabled | 1 | 3 | 4/33 |

Two uncertainty cases also require numerical bounds. The four missed answers involve a change of speaker inside a quotation or a change of observation time. All four returned unknown. Removing the induced operators tests dependency on the grammar. It cannot establish that the supplied rules are sufficient for unseen constructions.

BBH rose from 137/276 to 138/276. The only gain was the previously inspected second-person inventory question `reasoning_about_colored_objects/215`. All earlier successes remained correct. bAbI stayed at 320/320. The four SCAN samples stayed at 128/128, the full jump split scored 7,706/7,706 and the original clarification demonstration reached 528/528.

## Reproduce

Use separate clean worktrees for the two engine versions, the [original evaluation inputs](headline-rerun.md) and the trial script from this checkout. Set `INPUT` to the directory containing `bbh/` and `babi.tar.gz`. Run the following commands from the repository root.

```sh
set -eu
export PYTHONPATH='' PYTHONHASHSEED=0
OUT=$(mktemp -d)
git worktree add --detach "$OUT/before" f1f8580
git worktree add --detach "$OUT/current" 49bee78
for arm in before current
do
    python3 -BS tools/perspective_trial.py "$OUT/$arm" "$INPUT" > "$OUT/$arm.json"
done
python3 -BS tools/perspective_trial.py "$OUT/current" "$INPUT" --ablate > "$OUT/ablate.json"
python3 -BS tools/perspective_trial.py --report "$OUT" | cmp benchmarks/perspectives/report.json -
```

To check the evidence archive alone, extract it and run `python3 -BS tools/perspective_trial.py --report . | cmp benchmarks/perspectives/report.json -` from the extracted directory.
