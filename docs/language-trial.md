# Reading procedures from instructions

This historical trial describes the original reader. Its scores and prediction
digest require the historical checkout at `8bc31d3`. See the
[grammar migration comparison](semantics-trial.md) for current results.

## Evaluation protocol

Use Microsoft's [TaskBench](https://huggingface.co/datasets/microsoft/Taskbench/tree/d12764a8fa650f49f50507a02c3e707c71c67621)
`improved.parquet` test files for daily life APIs, multimedia and Hugging Face
tools. Set aside the first 20 rows per file for understanding the format and
developing the grammar. Exclude these 60 from the scored trial. Lock the solver
before evaluating the remaining 17,271 rows.

* Each inference receives only the instruction and the domain-wide tool catalog.
  No tool count, per-example tool set, task decomposition, links or parameters go
  into the solver. Save the predictions and their digest before reading held-out
  labels. Score in a separate pass. Keep abstentions in the denominator.
* Compare with a single-action baseline using Cawl's existing tool name and
  description scoring. Measure exact tool sets, exact directed graphs and micro
  precision, recall and F1 separately for tool IDs and directed edges.
  Use the annotated tool graph, ignoring argument values and duplicate IDs.
  Report multi-tool requests separately. This is a local structural check,
  not the full official parameter or end-to-end execution metric.
* Test ongoing progress separately. Replay each of the previously published
  48 original formal problems with the stateful API. Stop partway, reopen the
  progress store, finish the plan, and check every transition and goal with
  Pyperplan. Confirmations in this replay are synthetic. Do not invoke any
  external tools or treat simulation as evidence of a real-world effect.

## Can Cawl resume an existing plan?

**48 of 48 plans recovered the exact in-flight action and attempt ID.**
In every case, the saved prefix agreed with the independent replay, a duplicate
completion was rejected and the final world satisfied the formal goal. Pyperplan
checked all 895 actions and intermediate states. These are the same six domains
and 48 tasks from [the earlier planning trial](procedure-trial.md). This
measures recovery on known plans. [Inspect the restart traces](../benchmarks/language/restarts.jsonl).

In a separate [two-step file example](../benchmarks/language/demo.json), Cawl
tracked two actual conversions across sessions. Both outputs passed readback
and the two restored CSV records matched. The host ran the two predetermined
jobs. This example tests the integration with a local tool, with no general
claim about autonomous execution.

## Can Cawl infer the plan?

**The original single-action baseline won on overall exact graphs.** The new
reader identified more individual tools but lost 762 exact single-tool requests
in aggregate and gained 349 exact multi-tool requests. The normal tool router
is unchanged. Catalog reading remains opt-in.

| TaskBench requests | Count | Reader exact graphs | Single-action exact graphs |
|---|---:|---:|---:|
| Daily life APIs | 4,298 | 720 (16.75%) | 796 (18.52%) |
| Hugging Face tools | 7,438 | 982 (13.20%) | 1,303 (17.52%) |
| Multimedia | 5,535 | 1,224 (22.11%) | 1,240 (22.40%) |
| **All** | **17,271** | **2,926 (16.94%)** | **3,339 (19.33%)** |
| Single-tool subset | 6,245 | 2,577 (41.27%) | 3,339 (53.47%) |
| Multi-tool subset | 11,020 | 349 (3.17%) | 0 (0%) |

Tool ID micro-F1 rose from 30.02% to 50.61%. Directed link micro-F1 rose
from 0% to 17.83%. Only 3,155 requests (18.27%) matched the complete set of
tools even before considering links. A one-tool predictor cannot match a
multi-tool graph by construction. [Full scores and counts](../benchmarks/language/scores.json)
include precision, recall and abstentions.

The reader proposed 14,161 plans and abstained on 3,110 requests. Among
multi-tool rows it proposed too few distinct tools on 6,172, the right number
on 2,173, too many on 606, and none on 2,069. The largest gap is recognizing
all the actions. Fixing the order alone cannot recover the missing tools.

For example, the reader matched multimedia row 32 with `Video-to-Audio` →
`Audio Noise Reduction` → `Audio Effects`. On row 20 it chose `Image Colorizer`
but missed `Text-to-Image`. Row numbers start at zero in each original file.
Exact graphs ignore ordering between unconnected nodes, repeated uses of the
same tool ID, parameters and execution. Even an exact match can omit a detail
of the original instruction.

### Audit and replay

We recorded the protocol in `df27924`, froze the reader at `7d44e87`, and
saved the [prediction digest](../benchmarks/language/predictions.sha256)
in `79933a5` before grading. The first grading pass encountered malformed
annotations. We changed the grader to retain all 44 affected rows as exact
graph misses. Six had unreadable tool IDs and 38 had malformed link records.
The relevant micro counts skip only the unreadable component. The six with
unknown tool sets appear in neither size subset. Predictions stayed fixed.
A second run reproduced the predictions, verdicts and scores byte for byte.

Use a fresh output directory. The driver checks the [input hashes](../benchmarks/language/datasets.json)
and reads the instruction column during prediction. Grading reads tool and link
columns after checking the prediction digest. Install dependencies in a virtual
environment for these evaluation scripts.

```sh
python3 -m pip install pyarrow==20.0.0 pyperplan==2.1
export PYTHONHASHSEED=0
python3 -B tools/benchmark_instructions.py predict data/language-run --download
cmp data/language-run/predictions.sha256 benchmarks/language/predictions.sha256
python3 -B tools/benchmark_instructions.py grade data/language-run
cmp data/language-run/scores.json benchmarks/language/scores.json
curl -fLsS https://codeload.github.com/aibasel/pyperplan/tar.gz/586b99f060bfe457f359aa8b4bae1a299fa4e8c7 -o data/procedures.tar.gz
python3 -B tools/check_plan_restart.py data/language-run/restarts.jsonl
cmp data/language-run/restarts.jsonl benchmarks/language/restarts.jsonl
python3 -BS tools/plan_demo.py
```
