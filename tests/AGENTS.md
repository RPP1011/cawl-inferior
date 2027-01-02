# Regression checks

Use the standard library runner from the checkout root. Narrow discovery while iterating, then run the full suite before reporting regressions.

```sh
python3 -BS -m unittest discover -s tests -p 'test_rule*.py'
python3 -BS -m unittest discover -s tests
```

Set `CAWL_DOCKER_TESTS=1` for container integration on a host with Docker and the required images. Missing optional indexes or skipped integration tests should be visible in the report.

- Use fresh `solve.Session` instances for independent samples. Use a single session for teaching, observation, failure rollback and reset tests.
- Exercise supplied facts, changed facts and insufficient evidence. Check that an inspected answer agrees with its ordinary request, including type. Verify omission and cache isolation with `test_rule_audit.py` and `test_rule_inspection.py`.
- `test_release.py` checks release digests, documentation examples, links and historic totals. `test_agent_cli.py` checks the plan envelope and package inventory.
