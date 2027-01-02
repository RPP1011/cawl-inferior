# Learning which perspective supports a claim

[Lessons](../src/rulelab/language/perspective.json) · [Learner](../src/rulelab/language/roles.py) · [Counterfactual tests](../tests/test_role_learning.py) · [Full trace](../benchmarks/contrastive-roles/trace.json)

The [next experiment](recursive-scopes.md) adds support for nested beliefs. This page records the earlier version at `1e7683c`.

The role learner uses 61 supervised demonstrations. It learns once, on first use, from the bundled file. Evaluation and answer verification share the same cached grammar. No test question, answer or benchmark identifier enters training.

## One held-out example

> Tari thinks that Cora sees five otters. Nils believes Cora sees eight otters. Cora sees three otters. How many otters does Nils think Cora sees?

The question changes the verb from “believes” to “think.” The rewrite grammar finds the same outer record in both cases. The inner record describes what Cora sees. The composition program maps each output field to a field in one of those two records.

| Record | Predicate | Agent | Believer |
|---|---|---|---|
| Outer | asserts | | nils |
| Inner | observes | cora | |
| Composed query | observes | cora | nils |

RuleLab obtains that last row by intersecting the possible field projections across four paired clauses. The surviving projection is `(inner.predicate, inner.agent, outer.believer)`. The agent and believer vary independently. An example with an empty agent also constrains the projection.

The world contains three otter counts. Filtering by predicate and agent retains all three. Filtering by believer retains only report 1, with eight otters. The existing record program sums its quantity and the verifier replays the answer. Asking what Cora sees directly selects the report with an empty believer and returns three.

## Where the semantics come from

| Demonstrations | What the engine does with them |
|---|---|
| 29 heads | The existing rewrite learner intersects labels for repeated words across 26 subject–predicate pairs. The occupied field supplies the role for each predicate. Three subjectless phrases have fixed labels. |
| 8 additional forms | Learn argument order and which predicates occur with markers such as “can”. A marker observed with multiple predicates generalizes to other predicates. |
| 4 joined clauses | Learn which outer predicates take a complement, the intervening words and the field projection. |
| 11 positive and negative support judgments | Select the unique subset of fields that must agree. An explicit query requires all three fields. An unqualified inventory query requires an empty believer. |
| 6 judgments about partial evidence | Learn which query can fall back to bounds and which observations qualify. The selected fields require direct observations, allowing the observer to vary. |
| 3 sets of counts and intervals | The relational learner identifies maximum and sum. The existing Flow evaluator computes the two endpoints. These bound the observed union. The physical total may include unseen items. |

The baseline had 15 single-word definitions and 10 short examples. This version has zero single-word definitions. The supervision still specifies the world vocabulary, the meaning of speaker and listener through examples and the three fixed subjectless phrases. RuleLab supplies the three-field schema, the search over projections and equality tests, the one-level limit, open-name and pronoun handling, inventory and event parsing, and the policy of abstaining on unresolved evidence. The change added 177 and removed 68 runtime Python lines, a net increase of 109. It reduces hand-selected semantic decisions at the cost of more learning code and labeled data.

Changing a lesson can change the executed program. In a controlled test, teaching minima instead of maxima changes the lower bound for reports of eight and three from eight to three. Removing the only ownership versus observation contrast leaves multiple possible evidence keys. Training then raises an error. Another test teaches a previously unseen verb from two labeled statements and uses it with new names in a belief question.

## Results

The baseline is `f5e424e`. We froze the engine at `1e7683c`, then wrote [43 questions in 14 scenarios](../benchmarks/contrastive-roles/examples.json) and committed them at `9923fcc` before scoring. We made no changes to the engine after the freeze. The [fresh report](../benchmarks/contrastive-roles/report.json) and [earlier probe replay](../benchmarks/contrastive-roles/previous-probes.json) include per-question changes.

| Evaluation | Before | Learned | Clause links disabled | All role rewrites disabled |
|---|---:|---:|---:|---:|
| Archived BBH sample | 138/276 | 138/276 | — | — |
| Archived bAbI sample | 320/320 | 320/320 | — | — |
| Earlier perspective probes | 29/33 | 29/33 | 20/33 | 4/33 |
| Fresh perspective probes | 37/43 | 37/43 | 7/43 | 7/43 |

Every previously correct item remained correct. The fresh score includes 29 correct answers out of 35 answerable questions and all eight required abstentions. One abstention also requires the correct interval of 7 to 15. Six answerable questions received no answer. They involve two nested beliefs, a quotation or a change in belief over time. In each case even a simpler question over the same passage could fail.

The fresh set deliberately concentrates on embedded clauses. Questions share passages and some reverse the order of the same facts. A temporary vocabulary lesson appears in one scenario. These are targeted transfer checks. They do not estimate general language accuracy.

Both ablations abstained throughout the fresh set. Disabling clause links breaks the reading of mixed passages. For example, it also blocks the direct question about Cora, with the reason `Incomplete scoped observation.` This accounts for some of the 30 lost items. The earlier probes include simple passages and retain 15 correct direct answers with links disabled.

## Reproduce

Use the [archived inputs](headline-rerun.md) and set `INPUT` to the directory containing `bbh/` and `babi.tar.gz`. Run the commands in Bash from the repository root.

```sh
set -eu
export PYTHONPATH='' PYTHONHASHSEED=0
OUT=$(mktemp -d)
git worktree add --detach "$OUT/before" f5e424e
git worktree add --detach "$OUT/current" 1e7683c
for suite in perspectives contrastive-roles
do
    results="$OUT/$suite"
    mkdir "$results"
    file="benchmarks/$suite/examples.json"
    for arm in before current
    do
        python3 -BS tools/perspective_trial.py "$OUT/$arm" "$INPUT" --examples "$file" > "$results/$arm.json"
    done
    python3 -BS tools/perspective_trial.py "$OUT/current" "$INPUT" --examples "$file" --ablate > "$results/ablate.json"
    python3 -BS tools/perspective_trial.py "$OUT/current" "$INPUT" --examples "$file" --no-links > "$results/no_links.json"
    python3 -BS tools/perspective_trial.py --report "$results" > "$results/report.json"
done
cmp "$OUT/perspectives/report.json" benchmarks/contrastive-roles/previous-probes.json
cmp "$OUT/contrastive-roles/report.json" benchmarks/contrastive-roles/report.json
python3 -BS -m unittest discover -s tests -p test_role_learning.py
```
