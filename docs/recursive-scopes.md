# Learning nested perspectives

[Two additional demonstrations](../src/rulelab/language/perspective.json) · [Learner](../src/rulelab/language/roles.py) · [Recorded example](../benchmarks/recursive-scopes/trace.json) · [Fresh questions](../benchmarks/recursive-scopes/examples.json)

The earlier [role learner](contrastive-roles.md) stopped when one belief contained another. That also blocked direct questions about the same passage. Here we changed how RuleLab composes fields and added two labeled clauses to the 61 existing demonstrations. Both new labels describe an intermediate state, with no object, quantity or answer.

| Clause | Predicate | Agent | Believer |
|---|---|---|---|
| Omar believes Lena thinks | asserts | | omar > lena |
| Lena thinks that Omar believes | asserts | | lena > omar |

The labels specify the ordering convention. The learner uses RuleLab's existing `project` and `apply` functions to identify a sequence of input fields for each output column. It keeps a program only when it reproduces every demonstrated value, including empty fields. The two clauses also license an assertion followed by another assertion.

| Output | Recovered program |
|---|---|
| Predicate | inner predicate |
| Agent | inner agent |
| Believer | outer believer followed by inner believer |

The interpreter collects adjacent heads and reduces them from the inside out. It checks each transition against those observed in training before reducing. The same program applies at every depth. A missing inner believer contributes an empty sequence. The world stores the path as a scalar with ` > ` between names. A direct report retains its empty believer and a single name stays unchanged. The existing equality test therefore checks the entire path. Each name must be one lexical atom.

This design supplies the reduction procedure, hypothesis space and world schema in code. The demonstrations select the transition and field order. Reversing both labels reverses the resulting four-name path in the [counterfactual test](../tests/test_role_learning.py). The per-field learner requires an example that exposes all the participating values together. The ordered path represents attribution. It makes no inference that a belief is true.

## What the world contains

> Ken thinks Jae believes Zoe thinks Hugo sees seven flags. Ken thinks Sal believes Zoe thinks Hugo sees four flags. Ken believes Zoe thinks Hugo sees two flags.

The record projection preserves all three claims.

| Report | Predicate | Agent | Believer | Item | Quantity |
|---:|---|---|---|---|---:|
| 0 | observes | hugo | ken > jae > zoe | flag | 7 |
| 1 | observes | hugo | ken > sal > zoe | flag | 4 |
| 2 | observes | hugo | ken > zoe | flag | 2 |

For “How many flags does Ken believe that Jae thinks Zoe believes Hugo sees?” the interpreter binds the inner observation to Hugo. The successive projections produce `zoe`, `jae > zoe` and `ken > jae > zoe`. The existing inventory program selects report 0 and sums its quantity to get 7. Changing Jae to Sal yields 4. Removing the intermediate person yields 2. The path `ken > jae` has no report and the system abstains.

The same scope restriction applies to location events, relative positions and saved facts. The [world tests](../tests/test_perspectives.py) check that attributed locations do not change direct state. The old rollback test used a valid two-level belief as its invalid input. That exact fact now has a positive test. The rollback check uses an incomplete clause.

## Paired evaluation

We froze the engine at `3eb3120` after the change and wrote the new questions at `5a49463`. The baseline is `4a309e0`. The trial compared the same items in separate clean worktrees. No runtime code changed after the freeze.

| Sample | Before | After | Previously correct items lost |
|---|---:|---:|---:|
| Archived BBH sample | 138/276 | 138/276 | 0 |
| Archived bAbI sample | 320/320 | 320/320 | 0 |
| [Original perspective probes](../benchmarks/recursive-scopes/perspectives.json) | 29/33 | 29/33 | 0 |
| [Previous contrastive probes](../benchmarks/recursive-scopes/contrastive-roles.json) | 37/43 | 39/43 | 0 |
| [Fresh perspective probes](../benchmarks/recursive-scopes/recursive-scopes.json) | 12/41 | 38/41 | 0 |

The fresh set has 12 hand-written scenarios. It includes a temporary vocabulary lesson, repeated subjects, partial information and several questions per passage. The new score consists of 28 correct answers out of 31 answerable questions and 10 correct abstentions. One of those abstentions requires numeric bounds. The three misses all returned unknown. Two follow a pronoun whose intended referent is Lia, though the passage permits ambiguity. The third asks about a separate assertion alongside a negated belief. A clause the interpreter cannot read can still block the entire passage. Quoted speech and time remain unresolved on the earlier probes.

## Depth and evidence selection

The [generator](../tools/scope_depth.py) enumerates the 120 ordered paths of one through four names from a vocabulary of three, including repetitions. Each passage pairs two reports that differ in one name and in quantity. Two questions require the correct integer and source report index. The third asks about a missing alternative. This deliberately narrow test uses a fixed syntax, one object and one observer. It measures composition and selection under controlled changes.

| Believers | [Before](../benchmarks/recursive-scopes/depth-before.json) | [With both new lessons](../benchmarks/recursive-scopes/depth-current.json) | [New engine trained without those lessons](../benchmarks/recursive-scopes/depth-omit.json) |
|---:|---:|---:|---:|
| 1 | 6/6 | 6/6 | 6/6 |
| 2 | 0/18 | 18/18 | 0/18 |
| 3 | 0/54 | 54/54 | 0/54 |
| 4 | 0/162 | 162/162 | 0/162 |

All three runs abstained on all 120 missing alternatives. The baseline and withheld runs reject nested passages, so their abstentions alone say little about their ability to distinguish paths. Withholding the lessons removes both permission to nest and evidence for the projection. The separate order reversal test isolates which order was learned.

## Reproduce

Use the [archived inputs](headline-rerun.md). Set `INPUT` to the directory with `bbh/` and `babi.tar.gz`. Run in Bash at the repository root.

```sh
set -eu
export PYTHONPATH='' PYTHONHASHSEED=0
OUT=$(mktemp -d)
git worktree add --detach "$OUT/before" 4a309e0
git worktree add --detach "$OUT/current" 3eb3120
for suite in perspectives contrastive-roles recursive-scopes
do
    mkdir "$OUT/$suite"
    file="benchmarks/$suite/examples.json"
    for arm in before current
    do
        python3 -BS tools/perspective_trial.py "$OUT/$arm" "$INPUT" --examples "$file" > "$OUT/$suite/$arm.json"
    done
    python3 -BS tools/perspective_trial.py "$OUT/current" "$INPUT" --examples "$file" --ablate > "$OUT/$suite/ablate.json"
    python3 -BS tools/perspective_trial.py "$OUT/current" "$INPUT" --examples "$file" --no-links > "$OUT/$suite/no_links.json"
    python3 -BS tools/perspective_trial.py --report "$OUT/$suite" | cmp "benchmarks/recursive-scopes/$suite.json" -
done
for arm in before current
do
    python3 -BS tools/scope_depth.py "$OUT/$arm" > "$OUT/depth-$arm.json"
done
python3 -BS tools/scope_depth.py "$OUT/current" --omit-path-lessons > "$OUT/depth-omit.json"
python3 -BS - "$OUT" <<'PY'
import json, pathlib, sys
for f in pathlib.Path(sys.argv[1]).glob('depth-*.json'):
    result = json.loads(f.read_text())
    result['failures'] = len(result['failures'])
    assert result == json.loads((pathlib.Path('benchmarks/recursive-scopes')/f.name).read_text())
PY
```
