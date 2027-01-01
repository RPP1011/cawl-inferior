# Blind transfer to MBPP+

**The HumanEval+ planner added zero MBPP+ solves.** In each prompt format all three frozen revisions submitted byte-identical predictions, so enabling the planner produced no pass@1 gains or regressions. Its only changes to replies were six non-submissions.

| Public input format, all revisions | Functions | Abstentions | MBPP base pass@1 | MBPP+ pass@1 |
| --- | ---: | ---: | ---: | ---: |
| Original text, unchanged | 0 | 378 | 0/378 (0%) | 0/378 (0%) |
| Header inferred from public call | 169 | 209 | 112/378 (29.63%) | 87/378 (23.02%) |

The raw result is the end-to-end score on official prompts. The adapted result measures Cawl's Python search once it receives its usual input format. It includes every task, even when the adapter fails. Of 169 submitted programs, 57 failed the base tests and a further 25 failed the extended tests. Of all programs Cawl submitted, 51.48% passed both suites.

**Repeatability and cost.** All six inference replays reproduced the predictions and all non-timing trace fields. Both grades matched on every distinct task and program pair, with zero missing results and zero reported timeouts. Cawl's planner revision took 0.58 seconds for all raw prompts and 2.20 seconds for all adapted prompts on the shared CPU host. The two grading runs took 288 and 273 seconds including startup and reference computation. The full project suite passed 248 tests with Docker integration enabled.

For example, `Mbpp/11` requests removal of the first and last occurrences of a character. In the public example, removing the two occurrences of `l` in `hello` gives `heo`. Cawl emitted `a.replace(b, "")`, which removes every occurrence. It passed base and failed plus. An illustrative counterexample we constructed separately is `axaxa` with target `a`. The requested result is `xax` and the program returns `xx`. We did not inspect the grader's failing inputs.

## What the comparison measures

We [committed the protocol](../benchmarks/mbpp-plus/protocol.md) at `52b0ac4` before downloading the [full EvalPlus v0.2.0 release](https://github.com/evalplus/mbppplus_release/releases/tag/v0.2.0). No model code or rules changed. We used three detached commits.

| Revision | Role |
| --- | --- |
| `722ace0` | Original engine before the HumanEval+ work |
| `babb571` | Updated Python grammar alone |
| `12f0aab` | Same grammar plus shared-world synthesis planner |

The grammar-to-planner comparison measures the incremental effect of the new Python planner. All three revisions already use Cawl's broader shared-world infrastructure. This experiment cannot isolate the value of the entire world model.

**Blindness has a limit.** The original release [reported 27/96 on MBPP](../benchmarks/results.csv). Its task IDs are unavailable. We cannot exclude overlap with this release or interpret the old score as a matched baseline. We found no verbatim MBPP+ public descriptions or assertions in the 118 tracked Python files of the planner revision after lowercasing and collapsing whitespace. This screen cannot detect paraphrases or prior evaluation. Treat MBPP+ as observed for future development.

## Where the search stopped

All 378 public prompts include an assertion. None begins with a Python function declaration. To keep the two conditions separate, we evaluated the official text first and also ran a fixed mechanical adapter. It infers the function name and positional argument count from a plain example call, supplies anonymous argument names, and preserves the public question. The official entry point validates responses only. It never corrects the guessed name.

| Stage of the adapted run | Tasks |
| --- | ---: |
| Public prompts | 378 |
| Received a generated header | 366 |
| Header matched the required name | 361 |
| Matching header and at least one parsed example | 354 |
| Of those, submitted by the existing grammar | 164 |
| Of those, still unanswered | 190 |
| Unanswered with zero planner proposals | 184 |
| Unanswered with proposals checked against the example | 6 |
| Planner proposals selected | 0 |

The adapter left 12 prompts unmodified and inferred a different function name on five. Among seven prompts with a matching header but no parseable example, five received a submission from the grammar. That brings the adapted total to 169. The remaining 209 all count as failures. Every successfully parsed example set had just one demonstration.

**Trace example.** On `Mbpp/64` the public request calls for sorting records by their second field. The planner considered 35 ways to select a strided subset of positions, sort the subset and write it back. All 35 failed the example. The search varied which records to move but never considered which field was the sort key. In `Mbpp/724` the proposed plans summed ranges or decimal digits. None formed a power before the digit sum. Across the six searches, all 46 candidates failed their public example. There were no ranking ties. The [coverage audit](../benchmarks/mbpp-plus/diagnostics.json) reconstructs the proposal families after the prediction freeze without executing or grading additional programs.

A useful next experiment would teach the planner how to apply a key to each record and how to use one operation's result as the input to another. These are hypotheses for a separate development set. The measured engine stays frozen.

## Method

* Only public prompt text was passed to `Session.submit`. Each call received a fresh session and three seconds on CPU. No external tools or answer repairs. The adapter only reads syntax. The run used CPython 3.12.14, fixed hash seed and a single OpenBLAS thread.
* As in the [HumanEval+ trial](humaneval-plus.md), the entire reply must parse as Python and define the required function at top level. Other replies become a nonempty comment for grading. We retain all failures, timeouts and abstentions in the denominator. We never choose the better response between prompt formats.
* All six prediction files were frozen before grading. The driver verifies each prediction and prompt hash against its manifest and public input. EvalPlus 0.3.1 grades every distinct task and submitted source pair in one invocation per repeat. A task with the same program in different arms gets exactly the same grade. The 2,268 responses reduce to 547 distinct task and source pairs, including the abstention markers. The [report](../benchmarks/mbpp-plus/results.json) assigns the statuses to the original arms before computing pass@1. The pooled file's aggregate pass@k is discarded.
* The grader uses the upstream `evaluate(dataset="mbpp")` function, full base and extra tests, two workers and default test limits. The offline Docker container has a read-only root, no host mounts, no network and a disposable 3 GiB temporary filesystem. An initial 256 MiB temporary volume filled during reference-cache preparation and produced no scores. We retried unchanged samples. Rootless Docker reported no cgroup driver on this machine, so its requested CPU and memory limits are unverified. Use a dedicated sandbox to execute untrusted code.

## Replay

Clone the Git bundle or use a checkout containing all three revisions. Use Linux with Git, Docker, uv, curl and Python 3.12. The scorer dependencies are shared with HumanEval+. Start in the repository root.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
OUT=$(mktemp -d)
PY=python3.12
git worktree add --detach "$OUT/engine-start" 722ace0
git worktree add --detach "$OUT/engine-grammar" babb571
git worktree add --detach "$OUT/engine-planner" 12f0aab
curl -fLsS --retry 2 https://github.com/evalplus/mbppplus_release/releases/download/v0.2.0/MbppPlus.jsonl.gz -o "$OUT/official.jsonl.gz"
gzip -cd "$OUT/official.jsonl.gz" > "$OUT/official.jsonl"
"$PY" -BS tools/mbpp_inputs.py project "$OUT/official.jsonl" "$OUT/public.jsonl"
for mode in raw signature; do
  for arm in start grammar planner; do
    "$PY" -BS tools/mbpp_inputs.py generate "$OUT/public.jsonl" "$OUT/engine-$arm" "$mode" "$OUT/$mode/$arm"
    "$PY" -BS tools/mbpp_inputs.py generate "$OUT/public.jsonl" "$OUT/engine-$arm" "$mode" "$OUT/replay/$mode/$arm"
  done
done

mkdir -p "$OUT/context/site"
uv pip install --python-version 3.13 --no-deps --target "$OUT/context/site" \
  -r tools/requirements-plus.txt evalplus==0.3.1
chmod -R a+rX "$OUT/context/site"
docker pull python@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7
docker build --network none --pull=false -f tools/plus.Dockerfile \
  -t cawl-evalplus:0.3.1 "$OUT/context"
"$PY" -BS tools/mbpp_grade.py "$OUT" "$OUT/grade1.json"
"$PY" -BS tools/mbpp_grade.py "$OUT" "$OUT/grade2.json"
"$PY" -BS tools/mbpp_report.py "$OUT"
"$PY" -BS tools/mbpp_diagnose.py "$OUT" "$OUT/engine-planner"
CAWL_DOCKER_TESTS=1 "$PY" -BS -m unittest discover -s tests -v
```

For an offline audit, point `OUT` at the unpacked evidence and run `python3 -BS tools/mbpp_report.py "$OUT"`. This reads the saved submissions, manifests and statuses. It does not execute any generated Python.
