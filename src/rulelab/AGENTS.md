# Interpreter, planning and inspection

1. `interpreter.interpret` produces ordered `Query` and `Mutation` values. Validate request shapes here. `execution.Execution.run` stages and publishes the result after the plan succeeds.
2. `planner.Planner` handles planning inside operations. `binding.py` maps intent to typed goals. Use `composition.py` for ordering, projection and composition across relations, language and Python. See `flow/` for evaluation and rendering, `relational/` for induction and types, and `discovery/` for additional candidates.
3. Check `inspection.py` for request-scoped rule observations and `rule_audit.py` for isolated replays. Keep an application distinct from evidence of a changed answer. Avoid mutating cached grammars or registering verifier calls as extra applications.

The frozen grammar implementation includes `rewrite.py`, `notebook.py` and `roles.py`. Check the full digest list at the root. The active perspective learner is in `language/roles.py`. Test operation ordering with `test_rulelab_execution.py` and cross-domain composition with `test_shared_composer.py`.
