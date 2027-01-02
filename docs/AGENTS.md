# Documentation workflow

- Start with `usage.md` for JSON Lines, `rulelab-plan.md` for routing, `world.md` for session state and `rule-audit.md` for learned decisions. Use `resources.md` for optional assets.
- Run examples exactly as written in the specified session order. `tests/test_release.py` concatenates all JSON Lines blocks in `usage.md` and checks six replies. Update the test deliberately if that sequence changes.
- Check relative links from their containing file. Both root READMEs have release tests for local assets, including the cover link.
- For a measurement, link the runner and records, name the revision, split, denominator and optional resources, and report regressions and abstentions. Separate new measurements from the original frozen release.
