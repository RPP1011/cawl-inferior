# Builders, diagnostics and evaluation

Run tools from the checkout root. Many scripts depend on local data. Inspect their arguments and the corresponding guide in `docs/` before running a trial.

- `trace_request.py` accepts JSON Lines and adds selected function returns to the operation plan. `src/solve.py --trace-plan` emits the plan and response alone. Use the [rule audit](../docs/rule-audit.md) for demonstrations and omission experiments.
- `resources.py` builds optional dictionary, library, semantic or science resources from pinned archives in the ignored `data/` directory. Follow [resources.md](../docs/resources.md) for dependencies and overwrite behavior.
- `coverage_trial.py` checks the engine revision and import paths for language comparisons. Keep paired checkouts clean, use identical resources, and avoid a `PYTHONPATH` pointing at another checkout.
- Keep data preparation, inference and grading separate. For example, `plus_run.py` makes predictions and `plus_grade.py` handles grading. See [HumanEval+](../docs/humaneval-plus.md) for the container setup. Keep task IDs and hidden tests outside the solver.
