# Evidence-checked repair experiment

Use the same SWE-bench Live Verified snapshot as the previous causal trial.
Hold out 69 fresh issues from 18 projects. Sample by repository name with
an emphasis on numerical software, cap at six per project, sort by the
SHA-256 of the instance ID and require distinct unseen base revisions.
Exclude previous Live, Verified, Lite, original test and development IDs
and revisions. See [the selection](../../tools/checked_data.py) and
[frozen manifest](fresh.txt). The familiar xarray case is development
data and will be reported separately.

Compare 75a1685 with evidence-checked repair. Each sees only the report
and admissible Python files in the original checkout, with discovery and
causal mode enabled. One new session per issue per arm, at most one diff.
Keep abstentions in the denominator. Freeze the implementation before
inspecting held-out reports, predictions and grader data. No training on
reference changes, tests or successful solutions. Log both candidates
and rejected edits. Report independent target failures separately from
complete grades. Withhold success until all required tests are accounted for.
