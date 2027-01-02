# Program search

`problem.py` captures user examples, signatures and goal types. `proposals.py` assembles candidate families. `beam.py` bounds exploration and `review.py` tracks competing programs and probes. Return typed proposals to `../planner.py` for ranking and verification. Reuse the shared composer and evaluator.

Preserve search limits and deterministic ordering. Keep generated probe inputs unlabeled until evidence arrives. When changing pruning, compare selected programs, losses and candidate counts on identical inputs. Check `test_synthesis_review.py`, `test_synthesis_loop.py` and `test_python_synthesis.py`. See [program construction](../../../docs/program-construction.md).
