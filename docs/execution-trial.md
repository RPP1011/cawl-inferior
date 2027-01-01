# First executable repair trial

Freeze inference before inspecting the individual programs, issue examples or held-out results.
No per-project edits, learned history, benchmark names, gold patches, corrected programs or
test files enter the search. Each problem gets an empty session. Keep the full denominator.

* [QuixBugs](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf).
  Run all 31 Python tasks with JSON cases. The other nine of the 40 problems are outside
  this interface. Use the first ceil(n/2) cases in file order as examples. Predict at most
  one patch. Save every prediction before grading any on the remaining cases. Compare
  JSON values, including order, mapping Python tuples and iterators to arrays.
  Count repairs only when the original fails a visible case, the edit passes every visible
  and held-out case, and the original fails at least one held-out case. Report weaker
  outcomes separately. Published examples are a small test set, no proof of correctness.
* [SWE-bench test](https://huggingface.co/datasets/princeton-nlp/SWE-bench/tree/e48e2bd1e9fecd5bbd641e9414ac59da9f2e69f6).
  Use all 1,542 issues sharing neither ID nor base revision with Verified or Lite test.
  Measure how often reports alone provide at least two distinct literal calls to one
  unambiguous function with explicit desired outputs. Current behavior printed in a
  transcript is insufficient. Attempt eligible cases at their base commits. Only official
  harness passes count as resolved. Report coverage separately from grading.

Download the GitHub tarball from `https://codeload.github.com/jkoppel/QuixBugs/tar.gz/4257f44b0ff1181dedaedee6a447e133219fcebf`
to `data/quixbugs.tar.gz` and the dataset's `data/test-00000-of-00001.parquet` to
`data/swe-original.parquet`. `tools/execution_split.py` verifies the snapshots and
reads only the selected fields. Prior SWE-bench snapshots follow `tools/fresh_swe.py`.

## Results

**Two confirmed repairs out of 31 eligible functions (6.5%).** Both proposals
passed every visible and held-out check. The sample is too small to infer a
reliable success rate among future proposals. The split protocol was committed at
`2870dad`, the solver and grading code at `3908ca6`, and the predictions at
`bb0f423` before opening the held-out cases.

| Function | Generic edit | Visible failures before → after | Held-out failures before → after |
|---|---|---:|---:|
| `gcd` | Swap call arguments | 2/3 → 0/3 | 3/3 → 0/3 |
| `sieve` | Replace `any` with `all` | 2/3 → 0/3 | 3/3 → 0/3 |

For `gcd`, two calls reached `RecursionError`. Of 29 alternatives, branch 8
changed `gcd(a % b, b)` to `gcd(b, a % b)`. In the original, the second argument
never approaches the stopping condition. For `sieve`, branch 12 of 59 changed
the quantifier. With an empty prime list, `any` prevents the first prime from
ever entering the list.

Cawl tested 1,398 candidate edits across 129 visible examples. All 113 held-out
calls had distinct inputs from their function's visible examples. The original
was run on every held-out call, including those for abstentions. Only proposed
edits had a patched run. A null `after` denotes an abstention.

| Search outcome | Functions |
|---|---:|
| Proposed and independently confirmed | 2 |
| No tested edit passed all visible checks | 15 |
| Timed out on at least one original call | 6 |
| Equal minimum costs among passing alternatives | 3 |
| Original passed visible cases | 3 |
| An equal-cost or cheaper alternative remained outside the budget | 2 |

After seeing the two proposals, we checked all pairs of integers 0 through 15
against `math.gcd` and every upper bound 0 through 100 against trial division.
The original functions failed 240/256 and 99/101 respectively. The patches
passed 357/357. These additional checks were chosen after prediction, cover
small inputs and can overlap the public examples. They are separate from the
blind result. No code in `src/` imports the post-hoc checks.

**SWE-bench coverage was zero.** Across 1,542 disjoint issue reports, the
extractor recognized no standalone calls to a bare function with JSON literals
and an explicit expected value. It understands one-line equality assertions and
comments marked “expected” or “should return”. It excludes method calls, inputs
bound to variables, external fixtures and plain output transcripts. No repository
reached execution, no patch was submitted and no official harness was run.
The result measures input coverage. Work on repository repair needs to address
fixture construction and project environments before edit search can help here.

## Reproduction

See [execution setup](executable-world.md) for the pinned Docker image. Supply
the two files above. The report scan also needs PyArrow and the Verified and
Lite test snapshots checked by `tools/fresh_swe.py`. To fetch just those two
prior Parquet files, run `PYTHONPATH=tools python3 -c 'from fresh_swe import lite; lite(True)'`.

```sh
python3 -BS tools/benchmark_execution.py predict data/first-run
python3 -BS tools/benchmark_execution.py grade data/first-run
python3 -BS tools/check_execution_predictions.py
python3 tools/execution_reports.py data/first-run/reports.jsonl
```

Use an unused directory. The predictor writes a digest and refuses to overwrite
previous predictions. The grader verifies the digest and applies each submitted
diff with `git apply` in a temporary directory. The independent small-domain check
uses the locked repository predictions. Runtime limits and wall-clock timing are
machine-dependent. Compare the patch, outcome and case counts on a rerun.

* [Locked predictions](../benchmarks/execution/predictions.jsonl)
* [Held-out grades](../benchmarks/execution/grades.jsonl)
* [Independent small-domain checks](../benchmarks/execution/small.json)
* [SWE-bench coverage and manifest fingerprints](../benchmarks/execution/reports.json)
