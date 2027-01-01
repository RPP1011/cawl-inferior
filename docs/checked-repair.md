# Checking repair hypotheses in the shared world

The new path solves the xarray example we studied. It **lost one solve**
on a separate 69-issue SWE-bench Live Verified sample. Keep this mode
experimental. It is possible for a repair to work even when Cawl cannot
interpret the evidence for it.

| Paired evaluation | Previous patches | Previous solves | Checked patches | Checked solves |
|---|---:|---:|---:|---:|
| Familiar xarray example | 1 | 0/1 | 1 | 1/1 |
| Fresh Live Verified sample | 2 | 1/69 | 0 | 0/69 |
| Additional Live Full reports with multiple assertions | 0 | 0/16 | 0 | 0/16 |
| Generated array exercises | 0 | 0/24 | 24 | 24/24 |

Read the [paired scores, patch text, target IDs and hashes](../benchmarks/checked/report.json).
These are local experiments on selected samples. The replay and generated
exercises are development evidence. They do not increase either fresh score.

## What changed

Enable `repair.causal` to check every candidate from the original rules,
the learned expression edits and the array planner together. With the flag
off, the original static rules retain their previous behavior.

1. [Report observations](../src/repair_observations.py) preserve each
   example's line number and input bindings. Traceback frames carry the
   path, scope and failing expression. A matching syntax tree can locate
   the expression if line numbers differ between the report and checkout.
2. [The decision step](../src/repair_decision.py) keeps proposed edits
   as hypotheses. A static recheck alone cannot select one. A candidate
   must have a matching scope and local checks that fix a failure and
   preserve a control. The solver declines contradictory or incomplete
   evidence and multiple supported diffs.
3. [Array operations](../src/array_world.py) model rank, singleton
   insertion and right-aligned broadcasting without allocating arrays.
   [The edit planner](../src/array_repair.py) compares leading and
   trailing padding against observed shapes. It checks that the smaller
   operand stays on the same axes and that the original control's operand
   shape stays unchanged. It can handle a run of several axes.
   Shape compatibility is a limited prediction. It cannot establish
   numerical correctness, dtype preservation or arbitrary library behavior.

The syntax and operations are hand-implemented. The alignment is selected
from the report by comparing candidate outcomes. The solver does not
learn a new array API from source. No benchmark IDs, file paths, target
function names, numeric output shapes or per-issue solutions appear in the
repair logic. The known xarray failure motivated the design.

## Walk through the replay

In `pydata__xarray-9974`, the input report contains a successful call on
`(10,20)` and a failing call on `(10,20,30)`. Its frame names
`Dataset.polyfit` at line 9223. The same operation is at line 9209 in the
task checkout. Binding the statement to its syntax tree links the error
to multiplication with weights shaped `(10,1)`.

| Hypothesis | Working input | Failing input | Decision |
|---|---|---|---|
| Change the constructor's metadata check | No link | No link | Rejected |
| Add singleton axes at the beginning | Wrong alignment | Wrong alignment | Rejected |
| Add singleton axes at the end | Preserves `(10,1)` | Produces `(10,1,1)` | Selected |

```diff
-                rhs = rhs * w[:, np.newaxis]
+                rhs = rhs * w.reshape(w.shape + (1,) * (rhs.ndim - w.ndim))
```

The submitted code uses the rank of each runtime operand. It passed
`TestDataset.test_polyfit_weighted` with a four-dimensional input as well
as all 6,210 required regression checks. The earlier patch failed that
target. We reproduced the earlier patch byte for byte and reused its
recorded full grade from the same image and base revision. The checked
patch was independently graded. Both the initial implementation and the
frozen one submitted the same diff.

## Why fresh performance declined

The original rule changed `if not geoms` to `if geoms is None` in
`shapely__shapely-2226`. A multi-element array raises an error when tested
as a Boolean. The issue demonstrated the failure by creating geometry
objects in IPython and comparing calls with a list and with an array.
Cawl matched the constructor's frame but could not reproduce those objects.
The decision recorded `missing_replay`. In the published image, applying
only the benchmark tests failed the target. Applying the old edit made
it pass. Both runs passed all 5,454 required regression checks. One
unrelated test outside the required set failed in both runs.

On `geopandas__geopandas-3502` the old patch edited a different constructor
and failed the required test. The new path recorded `unlinked_scope` and
declined it. Four additional required regression checks failed in the
old patched run. The evaluation used disabled networking. We did not
run a matching unpatched GeoPandas control or attribute those failures
to the patch.

The same top five source files included at least one reference file in
63 of 69 reports. Twelve yielded linked frames. Four reached the decision
stage with eight proposals in total. The reader recovered no replayable
cases. On the follow-up, it read two assertions from one report and could
not bind them to a candidate. Neither solver submitted a patch on those
16 issues. The generalization test therefore found a real cost to
abstaining and no evidence of improved fresh solve rates.

The next experiment should compare the two existing modes against an
isolated runtime that can replay setup statements, construct library
objects and run a failing call alongside a successful one. Hold back
another disjoint set before making any inference changes. The Shapely
and GeoPandas grades are now development evidence.

## Inspect the model

Use one request per line in `python3 -BS src/solve.py`.

```jsonl
{"world":{"broadcasts":[{"left":[4,6,3],"right":[4,1]},{"left":[4,6,3],"right":[4,1,1]}],"collection":"broadcasts"}}
{"repair":{"causal":true,"discover":true,"files":{"ops.py":"def mix(x, gain):\n    return x + gain[:, None]\n"},"issue":"v = np.ones(4)\na = np.ones((4,6))\nb = np.ones((4,6,3))\nmix(a,v) # works\nmix(b,v) # fails\nFile /tmp/ops.py:2, in mix(x, gain)\n---> 2 return x + gain[:, None]\nValueError: operands could not be broadcast together with shapes (4,6,3) (4,1)"}}
{"world":{"collection":"array_operations"}}
{"text":"Select status from repair_hypotheses"}
{"world":{"collection":"repair_links"}}
{"world":{"collection":"repair_checks"}}
```

`repair_frames` and `repair_cases` retain the input observations.
`repair_links` connects hypotheses to report lines. `repair_checks`
compares predicted outcomes. `array_operations` connects the observed
shapes to syntax and operand names. Inspect `trace.decision` for the entire
record. As before, repair returns a diff. Neither reported code nor the
target project is executed on the host during inference. The reader is
limited to short Python statements, literal variables, simple calls and
stateless method assertions, plus annotated array examples tied to a
broadcasting error. It cannot handle arbitrary setup, imports or mutating
methods.

## Evaluation design

The [protocol and primary manifest](../benchmarks/checked/README.md)
were committed at `06ff2f5` before changing inference. Both arms used
`discover=true`, `causal=true`, identical issue and admissible source
files, the same top five rankings and a fresh session per task. There
was one submission per issue per arm. We used the prior solver at
`75a1685` and froze inference at `3da23d3`. Both prediction streams and
both sets of traces for all three splits reproduced byte for byte.
Reference patches entered only after prediction for measuring file overlap.

The [follow-up](../benchmarks/checked/followup.txt) was selected after the
primary run. We screened Live Full reports for an explicit broadcast error
with parenthesized shapes or two standalone assertion lines. This excluded
all Live Verified IDs and revisions and earlier standard splits. We found
no additional matching broadcast reports and took the first 16 eligible
assertion cases in hash order. The frozen solver stayed unchanged.

The [generated checks](../tools/checked_controls.py) use four operand
layouts, three arithmetic operations and both operand orders. Each repair
was evaluated on four new ranks with unseen sizes and values, using an
independent element-by-element calculation. Removing the control or
changing the traceback path led to 24/24 abstentions for each alteration.
Broadcasting also agreed with NumPy on all 14,641 pairs of ranks zero
through four with extents zero through two. The tests deliberately use
syntax the model can read.

## Reproduce

Use a clone with the prior history. From the project root, set up the
[Live evaluator and Python dependencies](causal-trial.md#reproduce) and
Docker. Download the prior Live data as well as the earlier standard
SWE datasets for exclusion checks. Use the original Parquet files in
`data/` as in [the selector](../tools/checked_data.py). Keep each run
directory fresh.

```sh
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
git worktree add --detach ../prior-cawl 75a1685
python3 -B tools/checked_data.py --fetch
python3 -B tools/checked_data.py --fetch --followup
for split in fresh final_demo followup
do
  flag=""
  if test "$split" = final_demo; then flag=--demo; fi
  if test "$split" = followup; then flag=--followup; fi
  python3 -B tools/checked_run.py data/checked/$split $flag --engine ../prior-cawl
  python3 -B tools/checked_run.py data/checked/$split $flag
done
for arm in prior checked
do
  python3 -B tools/checked_grade.py data/checked/final_demo data/live-evaluator pydata__xarray-9974 --demo --arm "$arm"
done
for key in shapely__shapely-2226 geopandas__geopandas-3502
do
  python3 -B tools/checked_grade.py data/checked/fresh data/live-evaluator "$key" --arm prior
done
python3 -B tools/checked_grade.py data/checked/fresh data/live-evaluator shapely__shapely-2226 --arm prior --control
python3 -B tools/checked_results.py data/checked data/live-evaluator
python3 -BS tools/checked_report.py data/checked > traces.html
python3 -B tools/checked_controls.py --engine ../prior-cawl
python3 -B tools/checked_controls.py
```

The grade commands above are specific to the recorded predictions. The
local Docker VFS run used the same published filesystems via the earlier
`--crane` option. The report generator checks the archived prediction and
trace digests. The evidence package can regenerate the viewer without
downloading the datasets.
