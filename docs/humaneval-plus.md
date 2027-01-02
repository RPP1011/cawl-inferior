# Python synthesis on HumanEval+

**Cawl solved 65 of 164 HumanEval+ problems (39.63% pass@1) in both full grades.** Sixteen newly passing programs reproduced across two paired evaluations, with no lost passes in either suite. That is a gain of 9.76 percentage points on changed programs. The same 164 public prompts were used for development and evaluation.

| Revision | Submitted | Abstained | Base pass@1 | HumanEval+ pass@1 | Repeated plus score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Starting point `722ace0` | 98 | 66 | 54 (32.93%) | 48 (29.27%) | 49 (29.88%) |
| Grammar changes `babb571` | 98 | 66 | 57 (34.76%) | 51 (31.10%) | — |
| Grammar and planner `12f0aab` | 111 | 53 | 70 (42.68%) | 65 (39.63%) | 65 (39.63%) |

All five runs graded 164 predictions with zero missing grades, reported timeouts or inference errors. The first raw gain of 17 includes HumanEval/15. Its submitted code was byte-identical in both revisions. The baseline received an extra-suite failure on the first grade and a pass on the second. The cause is unknown. We exclude it from the [repeated gains](../benchmarks/humaneval-plus/results.json).

The [grammar changes](../benchmarks/humaneval-plus/grammar.json) contributed three gains. The [planner comparison](../benchmarks/humaneval-plus/planner.json) isolates the other 13. Across all prompts, that fallback considered 345 plans on 20 problems, produced 13 functions and asked for clarification on seven. The final revision still missed 99 tasks, including 53 abstentions, 41 programs that failed the base suite and five that passed base only.

**CPU cost.** Four [alternating replay pairs](../benchmarks/humaneval-plus/timing.json) reproduced the frozen predictions byte for byte. Median elapsed time for all 164 prompts rose from 5.33 to 6.38 seconds, about 20%. The range was 4.68–8.22 seconds for the original and 4.77–7.64 seconds for the candidate on a shared AMD EPYC 9V74 host. The timed loop includes response generation and serialization. Grading was separate and took 101–105 seconds per run, including container startup. Some timing runs overlapped grading, so treat these as approximate shared-host costs.

## How the model works

The model starts with [Cawl's Python grammar](../src/rulelab/planner.py). It reads literal examples, including named arguments in two-line input and output blocks. Recurrence seeds must be contiguous from zero. Observations after a gap check the rule. A time limit, contradictory evidence or lack of a matching plan can lead to an abstention.

When the usual grammar returns no code and examples are available, a [second search](../src/rulelab/planner.py) tries [typed views](../src/rulelab/discovery/views.py). It can select a strided slice, permute it and copy the values back. It can also bind sequence roles, order coordinates, filter values or aggregate them. It uses hand-written operations with separate evaluators and Python renderings. Words and regular expressions still guide the ranking. The choices learned from examples include strides, offsets, sort directions, argument roles, steps and empty-result conventions.

The search tries at most 128 proposals. It stages `synthesis_examples` and `synthesis_plans` in the session's shared world. A query counts the examples, filters to exact matches and chooses the unique highest support score. A tie leads to clarification. The `checks` string has one bit per parsed example, in order. This planner is a fallback. Existing direct grammar results bypass it and can still be wrong.

### Inspect a decision

Run `python3 -BS src/solve.py` from the repository root and send both lines in the same session.

```json
{"text":"def tidy(events):\n    \"\"\"Sort every third value starting at index 1.\n    tidy([7,8,6,5,2,4,1,3]) => [7,2,6,5,3,4,1,8]\n    tidy([]) => []\n    \"\"\""}
{"text":"Select steps from synthesis_plans where matched = 2"}
```

The second answer is `["slice 1::3 / sorted / scatter"]`. Only one of 35 plans fits both examples. The selected program sorts a copy of positions 1, 4, 7 and so on, leaving the other positions intact.

The [frozen traces](../benchmarks/humaneval-plus/traces.json) include the world query graph, checks, and submitted code for four public prompts.

| Prompt | Plans | Exact | Decision |
| --- | ---: | ---: | --- |
| HumanEval/33 | 35 | 2 | Both slices fit. Language support selects stride three from offset zero. |
| HumanEval/87 | 8 | 1 | Scan matching cells. Sort by row ascending, then column descending. |
| HumanEval/135 | 3 | 1 | Select drops from the preceding value. Return the largest index or −1. |
| HumanEval/70 | 35 | 0 | No strided permutation explains the alternating order. Ask for clarification. |

## Protocol and limitations

* This is a development-set comparison. The repository had [already evaluated these tasks](base-trial.md), and we inspected public prompts and Cawl's own responses while designing the changes. We froze the engine before grading it. No task identifiers, reference solutions, hidden tests or per-task grades were supplied to the solver. HumanEval+ expands the checks on the same problems. It cannot establish broad transfer to new problems.
* One CPU response per prompt, a fresh `Session`, deterministic hash seed, and a three-second real-time inference deadline per item. Only the prompt text goes to the model. A submission must parse and contain the requested top-level function. A non-answer becomes a comment and counts as a failure. No repairs, answer selection across attempts or retries based on grade.
* The runner reads only the ID and prompt columns of the pinned [EvalPlus dataset](https://huggingface.co/datasets/evalplus/humanevalplus). The grader verifies all 164 prompt hashes against [release v0.1.10](https://github.com/evalplus/humanevalplus_release/releases/tag/v0.1.10) and checks the frozen predictions. [EvalPlus 0.3.1](https://github.com/evalplus/evalplus) runs its unmodified `evaluate` function, defaults for time limits, two workers, full base and extra suites. Plus requires both to pass. A missing grade invalidates the comparison.
* The evaluator runs as a non-root user in a read-only, network-disabled container with temporary storage and no host mounts. Only pass, fail or timeout statuses are exported. Rootless Docker on this host reported no cgroup driver, so the requested container CPU, PID and memory caps cannot be assumed enforced. Use a dedicated sandbox with working resource isolation for untrusted workloads.
* [Transfer checks](../benchmarks/humaneval-plus/transfer.json) were written after the candidate freeze to probe these specific operations. Each of eight synthetic prompts gets 20 additional inputs. Cawl's existing Docker sandbox executes submitted programs, checking the answer and that inputs remain unchanged. The baseline abstained on all eight. The candidate passed all 20 inputs for seven prompts and abstained on sorting odd positions by absolute value. These are targeted checks written by the same developer, with no claim of independent external validation.

## Replay from Git history

Use a clone containing the commits below or clone the supplied Git bundle. Run from the repository root on Linux x86-64 with Docker, uv, curl and Git. Use a new output directory for each replay. The original inference environment used Python 3.12.14 with PyArrow 27.0.0. Python 3.13 runs the grader. Only its evaluation dependencies are installed.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
OUT=$(mktemp -d)
uv venv --python 3.12 "$OUT/env"
PY="$OUT/env/bin/python"
uv pip install --python "$PY" pyarrow==27.0.0
PYTHONPATH=tools "$PY" -B -c 'from base_data import verified; verified("humanevalplus.parquet",True)'
curl -fLsS --retry 2 https://github.com/evalplus/humanevalplus_release/releases/download/v0.1.10/HumanEvalPlus.jsonl.gz -o "$OUT/plus.gz"
gzip -cd "$OUT/plus.gz" > "$OUT/official.jsonl"
mkdir -p "$OUT/context/site"
uv pip install --python-version 3.13 --no-deps --target "$OUT/context/site" \
  -r tools/requirements-plus.txt evalplus==0.3.1
chmod -R a+rX "$OUT/context/site"
docker pull python@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7
docker build --network none --pull=false -f tools/plus.Dockerfile \
  -t cawl-evalplus:0.3.1 "$OUT/context"

git worktree add --detach "$OUT/start" 722ace0
git worktree add --detach "$OUT/grammar-engine" babb571
git worktree add --detach "$OUT/candidate-engine" 12f0aab
"$PY" -B tools/plus_run.py "$OUT/start" "$OUT/baseline"
"$PY" -B tools/plus_run.py "$OUT/grammar-engine" "$OUT/grammar"
"$PY" -B tools/plus_run.py "$OUT/candidate-engine" "$OUT/candidate"
for arm in baseline grammar candidate; do
  python3 -BS tools/plus_grade.py "$OUT/$arm" "$OUT/official.jsonl"
done
for arm in baseline candidate; do
  mkdir -p "$OUT/recheck/$arm"
  cp "$OUT/$arm/inference.json" "$OUT/$arm/"*.jsonl "$OUT/recheck/$arm/"
  python3 -BS tools/plus_grade.py "$OUT/recheck/$arm" "$OUT/official.jsonl"
done
python3 -BS tools/plus_compare.py "$OUT/baseline" "$OUT/candidate" --repeat "$OUT/recheck"
python3 -BS tools/plus_compare.py "$OUT/baseline" "$OUT/grammar"
python3 -BS tools/plus_compare.py "$OUT/grammar" "$OUT/candidate"
"$PY" -B tools/plus_timing.py "$OUT/start" "$OUT/candidate-engine" "$OUT"
python3 -BS tools/plus_transfer.py "$OUT/start"
python3 -BS tools/plus_transfer.py "$OUT/candidate-engine"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests -v
```

To audit the recorded comparison without downloading data or running code samples, set `OUT` to the unpacked evidence directory and run the three `plus_compare.py` commands above. All model and grader code is in the source archive. The Git bundle also contains the earlier revisions needed for inference replay.
