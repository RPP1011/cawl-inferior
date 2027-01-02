# Working on Cawl

Run commands from the repository root on Python 3.11 or newer. More specific guides live alongside the affected code.

- `src/solve.py` owns a JSON Lines session. Start with `src/rulelab/interpreter.py` for routing, `src/rulelab/execution.py` for execution, and `src/shared_world.py` for session state. The architecture diagram in [README.md](README.md) links to the implementation.
- Keep reasoning in RuleLab. New observations enter the shared world, typed operations propose and verify results, and answers carry their evidence. Prefer reusable contrasts to one-off wording or benchmark-specific branches.
- Preserve the original release files listed in `benchmarks/core.sha256`. Extend adjacent modules. The release test checks each digest and the total byte count.
- `python/` is the installed launcher. `tests/` contains regression tests, `tools/` contains builders and evaluations, and `benchmarks/` records protocols and results. Local datasets in `data/` and generated resources stay outside Git. See [docs/resources.md](docs/resources.md).

## Quick checks

```sh
printf '%s\n' '{"text":"What is 3 + 4?"}' | python3 -BS src/solve.py
python3 -BS -m unittest discover -s tests
sha256sum --check --quiet benchmarks/core.sha256
```

Add `--trace-plan` to see ordered operations, or use `python3 -BS tools/trace_request.py` for a call trace. For the installed `cawl` command, see [launcher instructions](python/AGENTS.md). Keep tests and examples independent of private data. Report which optional resources and integrations ran when comparing results.

## Find the nearest guide

| Task | Guides |
|---|---|
| Launch and maintain the JSON Lines session | [Packaging](python/AGENTS.md) · [Runtime](src/AGENTS.md) |
| Interpret, plan and inspect a decision | [RuleLab](src/rulelab/AGENTS.md) · [Language](src/rulelab/language/AGENTS.md) · [Relations](src/rulelab/relational/AGENTS.md) |
| Evaluate and search typed expressions | [Flow](src/rulelab/flow/AGENTS.md) · [Discovery](src/rulelab/discovery/AGENTS.md) |
| Build semantic resources | [Concepts](src/concepts/AGENTS.md) · [Tools](tools/AGENTS.md) |
| Check and document changes | [Tests](tests/AGENTS.md) · [Benchmarks](benchmarks/AGENTS.md) · [Docs](docs/AGENTS.md) |
