# Replaying the six original Cawl benchmarks

[Paired results and changed task IDs](../benchmarks/headline/results.json) · [Runner](../tools/headline_trial.py) · [Historical evaluation](evaluation.md)

We ran both the original release (`47884e0`) and the build after the [operand binding change](operand-binding.md) (`8a687fd`) on the 1,912 examples in the original headline table. The release reproduced all six published totals. This comparison covers Cawl only. The neural baselines and the other comparisons in the historical figure were not rerun.

| Benchmark | Release | After operand binding | Change in correct answers |
|---|---:|---:|---:|
| BBH | 194/276 | 194/276 (70.3%) | 0 |
| bAbI | 320/320 | 320/320 (100%) | 0 |
| SCAN | 128/128 | 128/128 (100%) | 0 |
| SICK | 411/512 | 411/512 (80.3%) | 0 |
| PAWS-Wiki | 406/512 | 406/512 (79.3%) | 0 |
| HumanEval | 54/164 | 94/164 (57.3%) | +40 |

BBH, bAbI, SICK and PAWS reproduced even the same misses as the archive. Both versions got all 32 SCAN commands right on each of four splits. Both also scored 7,706/7,706 on the full SCAN jump test. One clarification per generated language raised each build from 264 to 528 correct out of 528 in the original clarification demo.

## What changed in Python generation?

Cawl submitted a function with the requested name on 98 prompts in the release and 124 in the later build. All 164 release replies matched the archived SHA-256 hashes. Of the 71 replies that changed, 40 turned failures into passes, with zero losses. The gains are cumulative across development. We inspected HumanEval failures during development, including problem 72, which accounts for one of these gains. The scores alone cannot establish transfer to unseen problems.

The original replay checks source hashes. We also graded the replies. Each prompt went to a fresh session once per build. We passed the complete function after the prompt to [OpenAI's original evaluator](https://github.com/openai/human-eval/blob/b9453e8f1865df0a0057a1383767caa400acfbcf/human_eval/execution.py). A separate offline container checked 145 distinct problem and source pairs with a three-second timeout per call and a positive control. Missing functions counted as failures. The release reproduced all 164 archived judgments.

A second project grader puts the tests and the solution in separate namespaces. It reports 54 and 93. The only disagreement is HumanEval/33. Some assertions call `sort_third` directly, so they raise a name error in the separate namespace. The table uses the upstream grader for both builds. HumanEval+ has a different test suite.

## Reproduce

Use Python 3.12 with DuckDB 2.0.1 and PyArrow 27.0.0. Set `OUT` to an empty absolute directory. Use `git worktree add --detach "$OUT/release" 47884e0` and `git worktree add --detach "$OUT/engine" 8a687fd`. In each worktree follow [resources](resources.md), including PyBot, the library, semantic tables and science passages. We shared the generated resources across both clean checkouts. The library held 441,373 entries and the science index held 13,397,378 sentences.

Place these local inputs under `$OUT/input/`. The [release instructions](evaluation.md) describe their formats.

* `bbh/` contains the individual [BBH JSON files](https://github.com/suzgunmirac/BIG-Bench-Hard/tree/main/bbh). The source tarball had SHA-256 `58c46704e71a945c26221df1537ce780131c1cd7e2f5b2b4417817ab223cf70c`.
* `babi.tar.gz` contains the English v1.2 tasks, SHA-256 `84f5296ab9a1ad0dc9464e08c491d65cd08830fca3acae9ab86f75e0fb81573c`.
* `SCAN/` holds the files identified in [scan.sha256](../benchmarks/scan.sha256).
* `test.parquet` is the [PAWS labeled final test split](https://huggingface.co/datasets/google-research-datasets/paws/resolve/main/labeled_final/test-00000-of-00001.parquet), SHA-256 `ae342ff12bb84b84b95f468abf5db6cb7c7bd578271299fe9c99be75b8132f4d`.
* `SICK.zip` contains `SICK.txt`. Zenodo returned HTTP 403 here, so we used the [RobZamp test mirror](https://huggingface.co/datasets/RobZamp/sick/resolve/refs%2Fconvert%2Fparquet/default/test/0000.parquet) as `sick.parquet` and ran `python3 tools/headline_trial.py "$OUT" --sick-mirror`. This validates the snapshot, restores the five fields used by replay and keeps the original pair IDs. All 512 sampled IDs matched.
* `HumanEval.jsonl.gz` comes from [openai/human-eval](https://github.com/openai/human-eval/tree/b9453e8f1865df0a0057a1383767caa400acfbcf). Set `HE` to that checkout.

Build the [original test image](base-trial.md) and [EvalPlus image](humaneval-plus.md) in Docker. Generated Python runs only in the isolated grading workers. Run the commands from the checkout that contains the runner.

```sh
set -eu
export PYTHONPATH='' OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
for arm in release engine
do
    for suite in BBH bAbI SCAN SICK PAWS HumanEval
    do
        python3 -B tools/headline_trial.py "$OUT" --run "$arm" "$suite"
    done
    dest="$OUT/$arm-results"
    python3 -B "$OUT/$arm/tools/clarify.py" > "$dest/clarify.json"
    python3 -B "$OUT/$arm/tools/scan.py" "$OUT/input/SCAN" > "$dest/scan-full.json"
    python3 -BS tools/grade_base_code.py "$dest/predictions.jsonl" "$dest/grades.json" "$OUT/input/HumanEval.jsonl.gz"
done
python3 -BS tools/headline_trial.py "$OUT" --openai "$HE/human_eval/execution.py"
python3 -BS tools/headline_trial.py "$OUT" > "$OUT/report.json"
```

The final command audits saved observations and hashes without executing submissions. For the standalone evidence archive, run `python3 -BS tools/headline_trial.py . > check.json` in its extracted root and compare with `cmp report.json check.json`.
