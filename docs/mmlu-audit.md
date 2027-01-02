# Why Cawl answered four MMLU questions

Cawl built **no executable program for 13,947 of 14,042 questions (99.32%)**. Only ten requests reached the function that compares a computed value to the options. Improving that comparison alone could rescue at most six answers in this run. The larger problem is forming a grounded question from the text.

The [audit record](../benchmarks/lfm2-vl/mmlu-audit.json) reproduces the [earlier diagnostic](../benchmarks/lfm2-vl/mmlu-diagnostic.json) exactly. Both produced four correct selections, zero wrong selections and 14,038 abstentions. The four correct selections all came from elementary mathematics. The zero-shot [protocol](../benchmarks/lfm2-vl/mmlu-protocol.json) differs from [Liquid's evaluation](lfm-scorecard.md).

## Where the requests stopped

| Furthest stage | Items | What the trace recorded |
|---|---:|---|
| No interpretation | 13,853 | The language compiler returned `unknown`. |
| Incomplete interpretation | 72 | A candidate parser fired and failed to bind its inputs. |
| Records without a plan | 22 | The records reader claimed the request and returned zero executable plans. |
| Event program without a supported answer | 85 | The event resolver found no answer with a proof. |
| Value without a unique choice | 6 | Three event answers, two arithmetic results and one ordering result had no unique match. |
| Selected and correct | 4 | Four arithmetic expressions produced values matching unique options. |

These groups are exclusive. **A route name does not imply successful binding.** For instance, all 22 requests routed to `records` lacked a plan. The [binder](../src/rulelab/language/reading.py) accepts a record reading even when that reading only carries a failure reason. It stops there to avoid unsupported guesses.

The [runner](../tools/mmlu_audit.py) traced the origins of exceptions that the interpreter converted into abstentions. Of 72 incomplete requests, 28 stopped in assignment exchanges, 26 in date interpretation, 15 in logical statements and one each in movement, testimony and compatibility. The compatibility case raised an `AttributeError` where the [reader](../src/rulelab/language/features.py) expects a name and action. The other 71 raised `ValueError`. These counts indicate where parsing broke off. They do not establish that those parsers were appropriate.

## What the model could see

We profiled the actual requests, counting each Python function body at most once per question. All 14,042 entered record grounding. Of those, 14,020 reached expression compilation, 13,941 reached narrative parsing and 289 reached the quantity ledger. These counts overlap. Only ten entered `reason.senses`. No request entered `wiki.search`, `science.query`, `reason.lookup`, `reason.choose`, the language comparison function or `Memory.pair`. Cached returns can skip a function body. The profile measures the listed functions, not every access to prior knowledge.

**Astronomy, row 250.** A question asks which planet has the Great Red Spot. Cawl tries records, expressions and narrative parsing, then abstains. In a separate session, sending the exact question through the explicit [Wikipedia request](wikipedia.md) returns Jupiter from the [Great Red Spot article](https://simple.wikipedia.org/wiki/Great%20Red%20Spot). That answer appears among the original choices. This is one hand-selected retrieval control. It contributes nothing to the benchmark score.

**Comparison, row 2302.** The world contains two reports with predicate `owns`, one for Samantha with 342 cards and one for Perry with 184. The question asks how many more cards Samantha has than Perry. The [learned trace](rule-audit.md) shows `scope.does.0.1` projecting “does Samantha have” to `owns samantha`. The [quantity reader](../src/rulelab/language/inventory.py) rejects the remaining words “than Perry” as an unresolved qualifier. No subtraction is proposed. Supplying the expression `342 - 184` directly produces 158 and selects the correct choice. The experimenter supplied the missing relation.

**Event interpretation, row 2144.** The question asks for the estimated difference between two library inventories. Cawl creates two `take` frames and asks for the winner of an ordering. This program cannot establish the requested estimate. An execution-stage abstention can originate in a mistaken interpretation.

## Controlled changes

The following zero-based file rows were inspected during diagnosis. These are development probes, excluded from the original score.

| Row | Original behavior | Intervention and result |
|---|---|---|
| 2112 | A division followed by addition produces 20 and selects the third choice. | Rotating the options one place left moves the selection to the second choice. |
| 2084 | A request starting with “Simplify” gets no interpretation. | Replacing that verb with “Compute” produces the expression `-(**(+(arg1, arg2), arg3), arg4)` and selects 7. |
| 2087 | The calculation returns −7. The minus symbol in the choices differs from the ASCII sign in the rendered value. | Replacing the minus symbol in all choices with the ASCII sign keeps the calculation unchanged and selects −7. |
| 2096 | Dividing 123 by 8 produces 15.375. The options express a quotient and remainder. | Converting every option to decimal notation selects 15.375 without changing the program. |

Every normal CLI reply and plan matched a fresh, in-process execution after JSON serialization. A second CLI run rotated all four choices one place left on every question. All four selections followed the answer text and all abstentions persisted. The index, route and grade digest matched the first diagnostic. There were no transport errors or malformed replies. Rotation tests presentation and indexing. Four selected answers provide little evidence about broader position bias.

## Reproduce

The measured engine was `d932bfb`, unchanged from the diagnostic for inference. The audit used Python 3.12.14 and DuckDB 2.0.1, the local [WordNet index with sense links](resources.md) and the [Simple English Wikipedia index](wikipedia.md) for the separate control. The full language profile excludes the manual controls. Use the pinned test file in the [download instructions](lfm-scorecard.md) and run from the checkout root.

```sh
python3 tools/mmlu_audit.py data/mmlu-test.parquet --wiki > data/mmlu-audit.json
cmp data/mmlu-audit.json benchmarks/lfm2-vl/mmlu-audit.json
python3 -BS -m unittest discover -s tests -p 'test_mmlu*.py'
```

Omit `--wiki` without the optional index. That removes the separate astronomy result. The [tests](../tests/test_mmlu_audit.py) use synthetic requests and the checked-in aggregate record. The solver receives questions and options only. Labels, row offsets and modified requests stay in the evaluator. No task-specific inference or training changes were made.

## Does a Wikipedia lookup close the gap?

The Great Red Spot example motivated a [follow-up control](../tools/mmlu_retrieval_control.py) on all 152 astronomy items. This is an exploratory test on a subject selected after inspecting the failures. It has no effect on the MMLU score.

For each item, the runner started a fresh session, asked the ordinary multiple-choice question, sent the same question without choices through `wiki.question`, then repeated the original multiple-choice request. The [results](../benchmarks/lfm2-vl/mmlu-retrieval-control.json) separate three observations.

* The normal path abstained **152 times before and 152 times after retrieval**. Two response records changed, but no final answer changed.
* The lookup produced evidence and a candidate on 151 questions. Three top candidates matched a unique choice after case and whitespace normalization. All three were correct. The other 149 had no unique match.
* On 12 questions a retained passage contained the correct choice verbatim as a whole phrase. Nine contained that choice alone among the four strings. Four other questions contained only a distractor. A mention can occur in a negation or an irrelevant passage. The test also misses synonyms and paraphrases.

The lookup can retrieve useful evidence. The presence of a table of passages in the world does not tell the interpreter which relation to verify. For the planet question, the missing step is to interpret the query as asking for a planet that hosts the specified feature, then check which candidate the passage supports. The lookup's own top candidate is only a hypothesis. The card comparison instead has both operands in the world and lacks the operation. These failures call for different tests.

With the same MMLU input and local [Wikipedia index](wikipedia.md), reproduce the control using `python3 tools/mmlu_retrieval_control.py data/mmlu-test.parquet`.
