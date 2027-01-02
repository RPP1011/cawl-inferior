# Grounding language

Ordinary questions pass through `reading.read`, `bind`, `execute` and `verify`. `word_rules.py` combines the rules in `word_rules.json`, and `claims.py` answers from them after every other reader declines. See [word rules](../../../docs/word-rules.md). `records.py` binds tables and inventories, `expressions.py` compiles calculations, and `events.py` handles narratives. Ground a reading from observations before choosing an option. Preserve replay against the staged input and abstention when evidence is insufficient.

For learned perspective, noun and reference behavior, inspect the adjacent JSON demonstrations and their learners in `roles.py`, `nouns.py` and `references.py`. Category evidence crosses into `../relational/senses.py`. Distinguish training, checks and new probes. Exercise a contrasting example where changing the observation changes the answer.

For a live inspection, send these lines to one solver session. Compare the first answer with an ordinary text request in a fresh session.

```jsonl
{"world":{"explain":{"text":"I see two field mice and a rat. How many rodents do I see?"}}}
{"world":{"collection":"rule_applications"}}
{"world":{"collection":"rule_effects"}}
```

The category query needs WordNet links. See `tests/test_language_gate.py`, `test_language_derivation.py` and `test_noun_grammar.py` for regression cases.
