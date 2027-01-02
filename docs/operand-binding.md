# How Cawl changed its answer on HumanEval/72

[Recorded trace](../benchmarks/operand-binding/trace.json) · [Matched scores](../benchmarks/operand-binding/results.json) · [Replay script](../tools/operand_trial.py)

## 1. What is the problem?

Given a list `q` and limit `w`, decide whether the list reads identically in either direction and its sum is at most the limit. Both conditions matter. Equality at the limit is allowed.

## 2. What did Cawl understand?

In the original `synthesis_intent` record, Cawl inferred `q=sequence[number]`, `w=number` and a Boolean output. The `synthesis_phrases` records called “palindromic list” unknown. “Sum of” and “less than or equal” were unbound. The latter already had a meaning from the [frozen reference grammar](retrieved-grammar.md). The compiler could compare individual values against a threshold but couldn't use an aggregate as the left operand. It also read “maximum” as a candidate operation within the name of the weight limit.

## 3. Which program did it choose?

The original program in the trace is reproduced verbatim.

```python
def will_it_fly(q, w):
    a, b = q, w
    return len(set([x for x in [x for x in a if a.count(x)==1] if x < b])) == 1
```

## 4. How did Cawl select it?

The recorded search attempted 2,539 constructions, including intermediate expressions and pruned candidates. It found one exact match for the four examples. No complete set of operations had been derived from the instruction, so matching the examples was sufficient. The selected expression's three steps are visible in `synthesis_derivation`.

| Public input | Values occurring once | After filtering below the limit | Exactly one distinct survivor | Expected |
| --- | --- | --- | --- | --- |
| `[1,2], 5` | `[1,2]` | `[1,2]` | False | False |
| `[3,2,3], 1` | `[2]` | `[]` | False | False |
| `[3,2,3], 9` | `[2]` | `[2]` | True | True |
| `[3], 5` | `[3]` | `[3]` | True | True |

## 5. What failed, and how was it repaired?

The examples accidentally make a count of survivors predict the right answer. The original program ignores order and never totals the list. Three additional inputs isolate the errors.

| Input | Old | Correct | Why |
| --- | --- | --- | --- |
| `[1,1,2], 6` | True | False | The reverse is `[2,1,1]`. |
| `[3,2,3], 4` | True | False | The sum is 8. |
| `[8], 8` | False | True | The limit is inclusive. |

The first change lets a whole-sequence operation supply the left side of a comparison. A literal, an explicitly named second argument or another reduction can supply the right side. The existing `Flow` can combine several independent checks with `all` or `any`. The comparison alone still accepts the first public case. This intermediate build kept the original submission.

The second change adds a general way to ask whether a transformation leaves a sequence unchanged. I supplied the terms and short labeled examples in [flow_lessons.json](../src/rulelab/flow/flow_lessons.json). The existing grammar matcher selected reversal for “palindromic” using lists of colors and letters. It selected ascending and descending order for the other two lessons. These labels were chosen after examining this failure. No task ID, specific argument name, flight vocabulary or solution template enters the model.

Cawl emitted the following program after both changes.

```python
def will_it_fly(q, w):
    a, b = q, w
    return all([(a == (a)[::-1]), (sum(a) <= b)])
```

The `synthesis_obligations` table lists three operations in order. They check invariance under reversal, compare the sum against argument two using `stdtypes.rst:148`, and combine the flags. For `[3,2,3], 4`, the execution records compare `[3,2,3]` to `[3,2,3]` and then 8 to 4. The flags are true and false. The final answer is false.

The verifier tried dropping each check. Removing symmetry failed the first public example. Removing the sum check failed the second. Both together passed all four. The original and revised programs also ran in the project's execution sandbox on five manually chosen probes. They passed 1/5 and 5/5 respectively.

## What the comparison establishes

| Build | HumanEval | HumanEval+ | MBPP+ |
| --- | ---: | ---: | ---: |
| Original | 93/164 | 87/164 | 93/378 |
| Aggregate comparisons | 93/164 | 87/164 | 93/378 |
| Comparisons and learned invariants | 94/164 | 88/164 | 93/378 |

HumanEval/72 changed from failing both suites to passing both. All 163 other submissions were byte-identical. EvalPlus 0.3.1 graded each of 165 distinct task and program pairs once in a network-disabled container. The three builds also ran on raw MBPP+ prompts. Every prediction matched the earlier frozen release byte for byte, so we verified the 378 task and solution hashes against the prior grades and reused them. The repository suite passed 365 tests with Docker integration enabled.

The parenthetical definition is important. The revised trace still marks “object”, “fly” and “balanced” as unknown. The binder supports a bounded set of whole-sequence properties, simple comparisons and up to four checks joined uniformly. More complicated expressions and mixed connectives may remain unbound. JavaScript rendering declines these new checks.

The [tests](../tests/test_relation_checks.py) cover computed comparisons, nonnumeric sequence symmetry, alternative wordings, comparisons against arguments with other names and conflicting or unresolved clauses. They are development checks. HumanEval/72 was the explicit development target. A broader generalization claim would require additional independent gains.

## Reproduce

Use the [EvalPlus setup](retrieved-grammar.md) for `PY`, the public data and grading images. Use one fresh directory `OUT` with the two releases and MBPP public projection. The command for MBPP below can independently regrade the entire pool.

```sh
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/before-engine" 47c15f1
git worktree add --detach "$OUT/comparisons-engine" 5e1de69
git worktree add --detach "$OUT/combined-engine" 5baf551
for arm in before comparisons combined
do
    "$PY" -B tools/operand_trial.py "$OUT" --infer he "$arm"
    "$PY" -B tools/operand_trial.py "$OUT" --infer mbpp "$arm"
done
"$PY" -B -c 'import sys; from base_data import rows; sys.stdout.write(next(t["prompt"] for t in rows("humanevalplus",["task_id","prompt"]) if t["task_id"]=="HumanEval/72"))' > "$OUT/72.txt"
python3 -BS tools/operand_trial.py "$OUT" --walk "$OUT/72.txt" > "$OUT/trace.json"
python3 -BS tools/operand_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS -c 'from pathlib import Path; import sys; from operand_trial import REVISIONS; from mbpp_grade import grade; p=Path(sys.argv[1]); grade(p,p/"grades.json",modes=("raw",),revisions=REVISIONS)' "$OUT/mbpp"
python3 -BS tools/operand_trial.py "$OUT" > "$OUT/results.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests
```
