# Word rules

Cawl reads a sentence by combining one rule per word. The rules are [data](../src/rulelab/language/word_rules.json), each with the demonstrations behind it. Cawl consults them only when no other reader has an answer.

```jsonl
{"reset":true,"text":"The capital of France is Paris. What is the capital of France?"}
{"reset":true,"question":"ATP is produced by the mitochondrion. Which organelle produces ATP?","options":["Ribosome","Mitochondrion"]}
{"reset":true,"text":"What is the capital of Peru?"}
```

The first two answer `Paris` and `Mitochondrion`. The third returns null with “Read, but no stated fact fills the gap.” That differs from a question with no reading.

## What a rule contains

| Field | Meaning |
|---|---|
| `words` or `open` | The words it applies to, or any word without a rule of its own |
| `category` | What it combines with. `X/Y` takes a `Y` on its right, `X\Y` takes one on its left |
| `args`, `meaning` | An expression over the fixed operators in [word_rules.py](../src/rulelab/language/word_rules.py). It cannot hold code |
| `demos` | Sentences with their claims, or with a paraphrase Cawl already reads |
| `origin` | `written` by hand, or `learned` from paraphrases in a search |
| `name`, `number`, `suffix`, `without`, `uniform` | Limits on spelling. A capitalized word inside a sentence is not a verb |

Words under `unread`, such as “might”, “if” and “he”, have no rule. A sentence containing one has no reading, so Cawl does not guess at it. Names in claims are stems and can look cut off.

## Inspect a change

```sh
python3 -BS tools/rule_diff.py new_rule.json --text "The cell has two membranes"
```

The command prints only the programs that the rule adds or removes, plus any demonstration it breaks. It saves nothing and exits with status 1 if a demonstration breaks. Use `world.explain` to see [which rules an answer used](rule-audit.md) and what happens without each one.

## When it answers

Exactly one claim must fill the gap. Cawl abstains when readings or facts compete, when a fact is denied, or when a later event involves the same things as a present state. Without choices, “which organelle” also needs a fact that the answer is an organelle. With choices, the reply lists the unproven kind under `unchecked`.

Limits:

- Every sentence supplied with the question must have a reading.
- There is no model of time beyond the later-event check, and no inference across facts.
- Rival readings are stored but not ranked. Many sentences therefore abstain.
- Unknown words can take any open role, so a reading can still be wrong.
- The rules for “that”, “and” and the helper “has” were learned in a search outside this repository. Cawl does not yet run that search itself.
