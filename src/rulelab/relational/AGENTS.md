# Relations and learned evidence

`grammar.py` binds demonstrated phrases. `algebra.py` defines types and operations. `induction.py` maps grounded observations to a finite vocabulary. Keep learned files declarative, with executable behavior defined by reviewed operations. `search.py` plans over types and phrases without target answers.

For sense decisions, follow `ontology.py` from WordNet nodes to paths, then `senses.py` from observable features to predicates learned by `predicates.py`. Preserve candidate evidence, rejected alternatives and the difference between missing evidence and an exclusion. Test unseen terms, ambiguity and changed demonstrations with `test_sense_policy.py`, `test_predicates.py` and `test_relation_induction.py`.
