# Inspecting learned rules in the shared world

An explanation asks two questions. Which learned rules ran, and which of them changed the answer when individually withheld? A rule can run without affecting the answer.

## Follow one answer

Start `python3 -BS src/solve.py` from the repository root. Send these JSON lines to the same session.

```jsonl
{"world":{"explain":{"text":"I see two coins. You own a bird. How many coins do I see?"}}}
{"text":"Select expression from rule_catalog where rule = scope.support"}
{"text":"Select output from rule_applications where rule = scope.support and case = 1"}
{"text":"Select failed from rule_applications where rule = scope.support and case = 1"}
{"text":"Select input from rule_examples where rule = scope.support"}
{"world":{"collection":"rule_effects"}}
```

Cawl returns **2**. The learned projection `scope.0.1` turns “I see” into `observes speaker` and “you own” into `owns listener`. The question maps “do I see” to `observes speaker`. The support rule learned `equal(predicate, agent, believer)` from positive and negative examples. The two decisions are `[true, false]`. The second report fails on both predicate and agent. Withholding the support rule leaves the answer unknown.

The reply retains the normal answer and derivation. Its `explanation` adds a case number, world revision, the ordinary execution plan, an application count, per-rule effects and the collection names. Pass `"options":["1","2","3"]` alongside `text` inside `explain` to use the standard multiple-choice path.

## Distinguish use from dependence

Continue the same session with the optional WordNet index and links installed.

```jsonl
{"world":{"explain":{"text":"I see two field mice and a rat. How many rodents do I see?"}}}
{"world":{"explain":{"text":"I see two field mice and one bird. How many birds do I see?"}}}
{"text":"Select input from rule_examples where rule = noun.0.1 and split = examples"}
{"text":"Select case from rule_effects where rule = noun.0.1 and changed = true"}
{"world":{"explain":{"text":"I see two salmon and a spoon. How many fish do I see?"}}}
{"text":"Select features from rule_applications where rule = sense.select and case = 4 and decision = rejected"}
```

“River banks” and “garden tools” demonstrate the projection that selects “mice” in “field mice”. The same rule ran in both cases. Only case 2 appears in the dependency query.

| Case | Question | Answer | Without `noun.0.1` |
|---|---|---:|---:|
| 2 | How many rodents? | 3 | Unknown |
| 3 | How many birds? | 1 | 1 |

In case 4, two candidate senses connect salmon to fish. The selected path has features `[1, 1, 2, 2]` and the rejected path has `[3, 2, 1, 2]`. These are the source rank, target rank, path distance and candidate count. Inspect `failed` for the failed clauses of the learned decision and `synset` for the candidate identifier.

## Query the evidence

Each collection supports the usual [world programs](world-programs.md). Use `{"world":{"collection":"rule_applications"}}` for complete rows.

| Collection | What each row means |
|---|---|
| `rule_cases` | One explained question with its choices, route, answer and any reason for abstaining. |
| `rule_catalog` | One observed rule with its pattern, expression, support and priority where applicable. |
| `rule_examples` | One source demonstration or check. The split distinguishes direct examples, longer compositions and held-out checks. |
| `rule_applications` | One decision in the original execution, ordered by `case` and `step`. This includes rejections and intermediate attempts. |
| `rule_effects` | One replay per case and distinct observed rule. The original `answer` is compared with `alternative`. The route and reason refer to that replay. |

## Scope and limits

* The interpreter runs the ordinary language plan in a private session snapshot. Each replay withholds one rule while retaining the other learned programs and their priorities. Verification uses the same omission. Its repeated work is excluded from the application count.
* A change means the answer changed, including a transition to or from abstention. An unchanged answer can hide a different derivation or a redundant rule. The experiment does not test groups of rules or retrain the grammar.
* The trace covers noun heads, quantity units, antecedents, perspective projections and support, and sense selection and exclusion. Other operations can contribute to the derivation. A zero count means the request used no instrumented rule. Existing observations are held fixed. Include an observation in the question text to inspect how it was read.
* Ordinary requests do not append cases. Diagnostic collections are read-only, excluded from implicit table selection and cleared on a new world revision or reset. The latest 16 cases fit subject to 512 rows and 64 KiB per collection. Older cases expire as whole units.
* Use up to 512 characters of text, up to 512 characters of JSON-encoded choices, and at most 16 distinct instrumented rules per question. If one case exceeds a collection limit or replay fails verification, the session keeps its previous evidence.

## Inspect a rule you taught

```jsonl
{"teach":[["dax","R"],["zup","B"],["dax twice","R R"]]}
{"world":{"explain":{"run":"zup twice"}}}
{"world":{"collection":"rule_examples"}}
{"world":{"collection":"rule_applications"}}
{"run":"zup twice"}
```

This uses the same notebook prediction as a standalone `run`. The third lesson teaches the projection `$1 $1`. Its example points to `/rules/2`. The command produces `B B`, becomes unknown when the projection is withheld, and still produces `B B` afterward. The replay removes the projection from a private copy of the notebook grammar. Lexical entries remain fixed. A notebook rule number is local to the current grammar revision. The trace covers reductions returned by the notebook. If it requests clarification, it publishes no reductions.
