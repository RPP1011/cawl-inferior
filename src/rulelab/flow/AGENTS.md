# Typed expressions

`binder.py` maps phrases and operands to candidate trees using the vocabulary and lessons. `definitions.py` is the starting point for derived operations built from existing nodes. Use `../composition.py` for shared transforms and `../relational/algebra.py` for types.

When extending `expression.Expr`, check inference, evaluation, description, substitution and Python rendering together. Test empty sequences, mismatched types and nested item scope. `render.py` handles a JavaScript subset. Keep unsupported cases explicit. Verify evaluator and renderer parity in `tests/test_typed_flow.py`, `test_flow_render.py` and `test_rulelab_flow.py`.
