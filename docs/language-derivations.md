# Which answers survive replay?

[Counts and routes](../benchmarks/language-derivations/routes.json) · [Graded results](../benchmarks/language-derivations/report.json) · [Adversarial tests](../tests/test_language_derivation.py)

The [previous language gate](language-routing.md) let a solver supply an answer after RuleLab selected its name. The current interpreter accepts a narrower set of computations. It has no route to the general option ranker, a default yes/no prediction, a stock conversation reply, or a Python callback that solves the whole question. Ordinary chat and questions without a supported reading can now return `answer: null`. This includes greetings, some factual questions and several kinds of word problem. Clients should check for a null answer before reading an option index.

## Inspect a decision

Run `python3 -BS tools/trace_request.py` with these input lines.

```jsonl
{"text":"What is 2 + 3 * 4?\n(A) 20\n(B) 14"}
{"text":"Tess went to the park. Tess moved to the library. Where is Tess?"}
{"text":"I see a green cap, a red scarf and a blue cap. What color is the cap?"}
{"question":"Which instrument sounds best?","options":["violin","piano"]}
```

1. The staged table has operands 2, 3 and 4. Flow evaluates `+(arg1, *(arg2, arg3))` to 14. Exactly one option matches, so the response is `(B)`. Operand slots are zero-based and expression arguments are numbered from one.
2. Two movement frames update the story. The query reads Tess's current location. The second event supports `library`.
3. Two caps match. The uniqueness check fails and the projection yields no answer.
4. Neither choice has a supporting interpretation. The system abstains.

## Enforcement and limits

[Execution](../src/rulelab/execution.py) runs the planner on a private snapshot. For a nonempty language answer, [verification](../src/rulelab/language/reading.py) binds the original request again against a fresh copy of the staged world. It re-executes the program and compares the entire JSON response, including the answer, option index, evidence and value types. A mismatch stops the turn before publication. Story comparisons use the same check on each side. Re-execution costs extra CPU time.

| Derivation | Inspect in the response |
|---|---|
| [Flow](../src/rulelab/language/derivation.py) | Typed expression, input observations, result and presentation. Callback primitives, bare operands and constant-only expressions are rejected. |
| [Records](../src/rulelab/language/records.py) | Program, graph, source paths and any temporary table rows. |
| [Events](../src/rulelab/language/events.py) | Parsed frames, query, supporting lines, steps and resulting state. |
| Spatial world question | Query steps and their source facts or objects. |
| [Text comparison](../src/rulelab/language/comparison.py) | Word alignments and features, followed by the Flow expression for the label. |

Replay checks reproducibility under the same interpreter and evaluator. A mistaken parse, an incorrect measurement or an unhelpful rule can reproduce exactly. The language readers still use explicit syntax patterns. The text comparison weights and thresholds remain heuristic. Arithmetic now uses Flow's numeric operations, so a calculation such as `1 / 3` prints a decimal. This guard covers ordinary `bind → resolve` requests. Explicit synthesis, notebook, scene, program and host tool protocols retain their own contracts. Internal Python modules are importable. This is an application invariant for these requests, with no protection against changes to the trusted evaluator itself.

## Paired results

| Original sample | Before 8ceddcf | Strict 1466665 | Strict answers |
|---|---:|---:|---:|
| BBH | 198/276 | 137/276 | 137 |
| bAbI | 320/320 | 320/320 | 320 |
| SICK | 411/512 | 411/512 | 512 |
| PAWS-Wiki | 406/512 | 406/512 | 512 |
| SCAN | 128/128 | 128/128 | Separate grammar evaluation |
| HumanEval | 95/164 | 95/164 | Separate synthesis evaluation |

BBH accuracy fell from 71.7% to 49.6% with abstentions scored as wrong. The 137 emitted answers all matched their targets on this previously inspected sample. There were 127 Flow derivations and 10 record computations. Among the 139 abstentions, 132 lacked a reading, one had incomplete operands and six had unresolved record queries. The 61 lost correct answers included 10 geometry and nine adjective-order questions. No previously incorrect BBH answers became correct relative to the baseline. These are development results on known inputs. They provide no estimate of accuracy on fresh questions.

The four language suites covered 1,620 requests. All 1,481 nonempty responses passed replay. The additional SCAN jump split scored 7,706/7,706. HumanEval used the pinned upstream checker on 119 distinct submissions. Three clarification messages changed capitalization. The generated functions were identical. The project checker still scored 94 on each revision, as explained in the [original rerun](headline-rerun.md).

## Reproduce

Use the [routing audit setup and commands](language-routing.md#reproduce) with `before` at `8ceddcf` and `current` at `1466665`. Use the audit tool from this report's checkout and add `--derivations` to each invocation of `tools/route_audit.py`. The baseline here uses the saved outputs of the previous rerun. The new revision regenerated all six samples. The route audit resubmits the four language suites, checks the evidence of every emitted response and compares per-example correctness with the saved run.

To recalculate scores from the evidence archive without executing generated code, extract it and run the following from the extracted directory.

```sh
python3 -BS tools/route_audit.py . --derivations --report > verified.json
cmp verified.json report.json
```
