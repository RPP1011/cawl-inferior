# Learning numeric phrases from library references

Cawl learned 20 phrase bindings. On 36 new numeric requests, Python went from 6 correct to 26 and table interpretation from 0 to 23. The improvement depended on recognizable wording. **All 542 EvalPlus submissions were identical across the three builds.** The new grammar changed how some questions were read, with no change to benchmark correctness.

[Results](../benchmarks/retrieval/results.json) · [Selected traces](../benchmarks/retrieval/traces.json) · [Frozen grammar](../src/rulelab/flow/retrieved_lessons.json) · [Acquisition](../tools/acquire_grammar.py) · [Probe definitions](../tools/retrieval_probes.py)

## Where learning happens

The offline importer searches four versioned files from [Python](https://github.com/python/cpython/tree/v3.13.2/Doc/library), [NumPy](https://github.com/numpy/numpy/blob/v2.1.3/numpy/_core/fromnumeric.py) and [pandas](https://github.com/pandas-dev/pandas/blob/v2.2.3/pandas/core/window/expanding.py). It checks their hashes and extracts headings, table cells, aliases and decorator metadata. It reuses the library index for NumPy symbols. Downloads are read as text. A fixed list of locally installed numeric APIs supplies the observed input and output pairs. For expanding windows we also check a printed example against the local API.

The [learner](../src/rulelab/relational/induction.py) calls the grammar's existing observation matcher. Its 563 candidates cover numeric reductions, comparisons, typed compositions and pairs of running states. These are explicit design choices. The label and best fitting operation come from the observations. The shortest explanation must be unique and pass separate checks. A tie stays unresolved even if a verification case would distinguish it.

| Kind of observation | Verified entries | Example interpretation |
| --- | ---: | --- |
| Name for an operation | 16 | “strictly greater than” binds to a comparison |
| Composition | 5 | Population variance centers each value on the mean, squares it and averages |
| Stateful procedure | 1 | An expanding mean divides a running sum by a running count |

Seven of 29 entries were declined, including sample variance, sample standard deviation and expanding median. Several verified entries already existed in the grammar. There were 17 new direct bindings and 3 by analogy. For instance, the words “expanding” and “running” agreed on sum, maximum and minimum, allowing transfer to mean. This is a heuristic and may fail in a different domain.

The shared world exposes `grammar_evidence` and `grammar_bindings`. The frozen file stores identifiers for bounded operations and their provenance. Loading it extends the existing vocabulary. Simple aliases can enter ordinary typed relation search. Compound operations go through the same `Program`, `Flow`, example verification and code rendering used by the existing system. Clearing source citations leaves the selected operations, values and Python unchanged. There is no network request, online update or document lookup during inference.

## Inspect a successful plan

```python
from solve import Session

s = Session()
print(s.submit({"text": "Select operation from grammar_bindings where phrase = running average"}))
print(s.submit({"world": {
    "observe": {"meter": [{"v": x} for x in [2, 6, -3, 9]]},
    "relation": {"from": "meter", "fields": ["v"], "goal": "number",
                 "intent": "How many times was the running average strictly greater than 2?",
                 "render": "python"}
}}))
```

Use `PYTHONPATH=src python3 -BS`. Cawl projects the current sum and count into the mean, tests that value and counts the accepted rows.

| Reading | State after update | Mean | Above 2 |
| ---: | ---: | ---: | --- |
| 2 | (2, 1) | 2 | No |
| 6 | (8, 2) | 4 | Yes |
| −3 | (5, 3) | 1.667 | No |
| 9 | (14, 4) | 3.5 | Yes |

The answer is **2**. In the traces the scan cites `expanding.py:366` and the test cites `stdtypes.rst:150`. “How many” supplies the existing counting operation.

## What transferred

We froze the learned file in `10e0c4e` and committed the [new prompts](https://github.com/RPP1011/cawl-inferior/commit/31a9b9b) before scoring. The prompts are author-designed diagnostics for supported numeric operations. They share 12 meanings and are correlated. Each Python request includes one demonstration. The table request gets an explicit result type and no demonstration. Each must pass all 20 additional inputs, including duplicates, signs and fractional values. The numeric tolerance is 1e-7, with exact booleans and no input mutation for Python. The inputs keep each requested statistic defined.

| Wording | Python before → frozen | Table before → frozen |
| --- | ---: | ---: |
| Direct phrase | 1 → 12 / 12 | 0 → 12 / 12 |
| Reworded with a related phrase | 2 → 11 / 12 | 0 → 11 / 12 |
| Described without naming the target operation | 3 → 3 / 12 | 0 → 0 / 12 |
| Total | 6 → 26 / 36 | 0 → 23 / 36 |

All 23 requests solved through both interfaces used a cited operation. Prior regression probes remained at 63/63 for compositions and 12/18 for rewordings. During development, the 250 ms execution sandbox sometimes timed out under load. The final harness records first attempts separately and allows three identical retries only on timeout. The final run had zero timeouts.

“Does the running mean ever become negative?” still fails. The trace recognizes “running mean” and “negative” but misses the existential meaning of “ever become.” The table path abstains. The Python search chooses `all(x < 0 for x in a)`, which agrees with the single demonstration. On `[-7, 1, 4]` the first prefix is negative and the emitted program returns false.

## EvalPlus

| Dataset | Submitted | Base passes | Plus passes in each build | Change |
| --- | ---: | ---: | ---: | ---: |
| HumanEval+ | 124/164 | 93 | 87/164 (53.05%) | 0 |
| MBPP+ | 173/378 | 120 | 93/378 (24.60%) | 0 |

The final grade had no missing results or reported timeouts. Across four grades of identical HumanEval+ submissions the totals were 86, 87, 87 and 87. Only HumanEval/139 varied. The two MBPP+ totals were 94 and 93. Only Mbpp/589 varied. The cause is undetermined. Each comparison uses the same verdict for the same submitted program across all builds.

We used EvalPlus 0.3.1 in a network-disabled container with HumanEval+ v0.1.10 and raw MBPP+ v0.2.0. Each public prompt got one fresh session and a three-second inference budget. Abstentions count as failures. We verified identical prompt hashes, submission flags and prediction bytes before sharing grades.

Of the 153 HumanEval and 354 MBPP prompts with encoding records, prompts flagged with unfamiliar combinations fell from 14 to 9 and from 37 to 31. That flag covers only combinations of familiar words. Of 30 changed traces, 23 were outside the numeric sequence types, 6 could not bind a complete plan and 1 contradicted the examples. No submitted solution carried a new cited obligation.

* **HumanEval/69** moved “greater than or equal” from unknown to unbound. The left operand is a frequency and the right operand is the corresponding value. The current comparison can take an item and a constant or second input. It cannot bind this pair of computed operands.
* **Mbpp/167** now recognizes the comparison, but its input is a scalar. The numeric flow expects a sequence and cannot construct the requested search over powers.

The next useful experiment is typed binding of computed operands and quantifiers within the existing planner. These examples are diagnostics. No issue or benchmark identifier, task solution or hidden test is used by the learner.

## Reproduce

We tested acquisition with Python 3.12.14, NumPy 2.3.5 and pandas 2.2.3. The inference engine needs none of the external reference libraries. A cold cache requires network access to the four pinned references. Add `--query expanding` for a narrower search using a separate output file.

```sh
OUT=$(mktemp -d)
python3 -B tools/acquire_grammar.py "$OUT/refs" "$OUT/learned.json" --observations "$OUT/examples.json"
cmp "$OUT/learned.json" src/rulelab/flow/retrieved_lessons.json
sha256sum "$OUT/learned.json"
```

The frozen SHA-256 is `ea5fd88b474df00711ea10aa399a19c9b46b378b13eb00f7fd86836736aed96e`. During an initial run, a data loader changed Python's search path, allowing a lazy import from another checkout. We discarded that comparison, isolated the imports, and checked loaded module origins. We also removed a planner dependency on source citations after initial testing. We reran all arms on the same prompts and unchanged learned file. These are development benchmarks and the final implementation has seen the diagnostics.

Follow [HumanEval+ setup](humaneval-plus.md) and [MBPP+ setup](mbpp-plus.md) to prepare the pinned public parquet, releases, Python environment with PyArrow (`PY`) and local EvalPlus image. Put the HumanEval+ release at `$OUT/official.jsonl` and MBPP+ at `$OUT/mbpp/official.jsonl`. The probe sandbox uses the [pinned Python image](../src/world_execution.py). Run from the repository root.

```sh
export PYTHONHASHSEED=0 PYTHONPATH=tools OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/baseline-engine" 92ae170
git worktree add --detach "$OUT/control-engine" ad19a4c
git worktree add --detach "$OUT/candidate-engine" df76a84
git diff --name-only ad19a4c df76a84
python3 -BS tools/mbpp_inputs.py project "$OUT/mbpp/official.jsonl" "$OUT/mbpp/public.jsonl"
for arm in baseline control candidate
do
    "$PY" -B tools/retrieval_trial.py "$OUT" --infer he "$arm"
    "$PY" -B tools/retrieval_trial.py "$OUT" --infer mbpp "$arm"
done
python3 -BS tools/retrieval_probes.py "$OUT" > "$OUT/fresh.json"
python3 -BS tools/retrieval_trial.py "$OUT" --prior > "$OUT/known-probes.json"
python3 -BS tools/retrieval_trial.py "$OUT" --grade-mbpp
python3 -BS tools/retrieval_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/retrieval_trial.py "$OUT" > "$OUT/results.json"
python3 -BS tools/retrieval_trial.py "$OUT" --traces > "$OUT/traces.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests
```

The control and final build differ only in `src/flow/retrieved_lessons.json`. The audit accepts optional earlier grade records under `rechecks/` only when their program fingerprints and evaluator match. Elapsed times and upstream verdicts can vary.
