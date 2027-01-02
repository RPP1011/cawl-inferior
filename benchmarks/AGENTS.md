# Evaluation records

`core.sha256` pins the release implementation. `results.csv` and `outcomes.csv` record the original comparisons. Keep follow-up trials in their own directories with reproducible commands and revision IDs. See [evaluation.md](../docs/evaluation.md) and [headline-rerun.md](../docs/headline-rerun.md).

Keep prompts, held-out targets and scoring data separate from learned lessons. Freeze the engine before grading. Compare paired item IDs and report wins, losses, errors and abstentions. Flag probes used during development. Leave downloaded datasets and generated indexes out of source control.

For [LFM2-VL-3B](../docs/lfm-scorecard.md), `python3 -BS tools/lfm_scorecard.py` lists published targets. Use `--require-all` with an evidence file to enforce strict wins over both the publication and matched runs. Preserve raw point units, per-language results and split metadata.
