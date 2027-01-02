[English](README.md) · [简体中文](README.zh-CN.md)

[![Open the Cawl Inferior source folder with Guilliman](docs/assets/cover.png)](src/)

# Cawl Inferior

Cawl is a heuristic language system that learns grammars, tracks events, solves word problems and writes Python. The original **374 KB** figure covers the [frozen release files](benchmarks/core.sha256) only. The current system also includes the shared world, typed expressions, program search and other extensions.

## Start here

* [Agent guide](AGENTS.md) maps the runtime, tests and evaluation tools. The guides inside each directory cover local conventions.
* [Install the CLI](docs/agent-cli.md) or pipe JSON Lines to `python3 -BS src/solve.py --trace-plan`. The installed `cawl` command uses the same interpreter.
* [Audit learned rules](docs/rule-audit.md) to see which demonstrations taught a projection, why a competing reading failed and whether removing one rule changes the answer.
* [Cawl on 15 language and vision benchmarks](docs/lfm-results.md) reports scores and traces failures, with [published LFM2-VL-3B targets](docs/lfm-scorecard.md) for context.

## How Cawl works

[![Input and the current world enter RuleLab. It produces ordered queries and mutations that lead to an answer and an updated world.](docs/assets/architecture.svg)](docs/assets/architecture.svg)

The [RuleLab interpreter](src/rulelab/interpreter.py) reads **the input and the current world**. It produces one or more ordered operations. A query asks for a result. A mutation changes what later steps can see. [Execution](src/rulelab/execution.py) runs the operations against a staged world and publishes the result when the last step succeeds.

| Request | Operations in order |
|---|---|
| Inspect a saved table | Query the table |
| Supply values and ask for a calculation | Stage observations → query a relation |
| Provide a function description and examples | Query and verify candidate programs → record synthesis evidence |
| Teach a rewrite and try it | Stage the lesson → apply it if accepted |

[Planning](src/rulelab/planner.py) happens within the operation. The [interpreter](src/rulelab/binding.py) binds a table calculation or function request to typed inputs and a goal. The [RuleLab composer](src/rulelab/composition.py) orders learned operations and applies them to whole inputs, groups or individual values. The [same tree](src/rulelab/flow/expression.py) can evaluate a query or render Python.

RuleLab first checks the expression supplied by the grammar. When it needs more candidates, the same planner calls [discovery rules](src/rulelab/discovery/proposals.py), including a [bounded beam search](src/rulelab/discovery/beam.py). [The migration guide](docs/rulelab-discovery.md) shows how to inspect a selected program, update old imports and reproduce the paired measurements.

[Typed binding and vocabulary coverage](docs/typed-binding.md) shows how RuleLab reads operations over different input types, what changed on HumanEval+ and MBPP+, and how to inspect all senses of an English word or phrase. The [optional dictionary](docs/resources.md) covers 147,306 WordNet headwords.

RuleLab can [test competing interpretations](docs/sense-trial.md) of a table or Python request. Inspect the predictions, label a distinguishing input and see how a phrase enters or leaves the session grammar.

The [expression audit](docs/decomposition.md) follows 81 former single-primitive programs through RuleLab. It shows how to reuse intermediate results and which operations still rely on specialized code.

For ordinary language questions, [RuleLab replays the derivation](docs/language-derivations.md) from the request and staged world before publishing an answer. Unsupported questions return `answer: null`. Removing the direct solvers and chat fallbacks reduced BBH from 198 to 137 correct out of 276. The other five original benchmark scores held steady.

[Perspective in the shared world](docs/perspectives.md) shows how RuleLab distinguishes direct observations, beliefs and explicit counts. The subsequent BBH run scored 138/276 with all 137 previous successes retained. The [contrastive role experiment](docs/contrastive-roles.md) replaced single-word definitions and several hand-selected semantic rules with labeled demonstrations. BBH stayed at 138/276 and both versions scored 37/43 on new perspective questions.

The [nested perspective trace](docs/recursive-scopes.md) shows how two additional demonstrations taught RuleLab to preserve the order in “Ken thinks Jae believes Zoe thinks…” The previous set rose to 39/43. On 41 new questions the score rose from 12 to 38.

[The BBH recovery audit](docs/language-recovery.md) traces all 61 earlier losses. RuleLab recovered 38 and reached 192/276 on that sample. The [WordNet and learned rules trial](docs/wordnet-rules.md) then raised the full BBH development score from 4,203 to 4,358 correct out of 6,511. Wrong answers stayed at 64 and abstentions fell to 2,089.

[Learning sense selection](docs/sense-policy.md) replaced three handwritten category decisions with predicates learned from contrasts. All 6,511 BBH answers stayed unchanged. Both versions passed 27 of 36 fresh probes, including only 3 of 8 deliberate ambiguities.

[Composing noun phrases](docs/noun-grammar.md) shows how learned head and antecedent projections handle “field mice” and “pairs of sunglasses”. BBH rose to 4,363 correct, with 66 wrong and 2,082 abstentions. The follow-up probes exposed a partial participant match behind one correct answer.

Use `python3 -BS tools/trace_request.py` to see the plan alongside the answer. [Inspect a conflict, a recovery and the paired benchmark results](docs/rulelab-plan.md).

When a request leaves the grouping of positions or the order of operations open, RuleLab can [compare competing interpretations](docs/interpretations.md). It keeps each prediction in `synthesis_plans`. If several readings fit the examples, Cawl can propose an input that distinguishes them and use your answer in the same session.

### Teach one rule and use it twice

Run `python3 -BS src/solve.py` and paste these four lines into the same session.

```jsonl
{"teach":[["dax","square"],["zup","sum"],["dax kel zup","sum square"],["zup kel dax","square sum"]],"run":"dax kel zup"}
{"world":{"observe":{"signals":[{"v":2},{"v":4},{"v":6}]},"relation":{"from":"signals","fields":["v"],"intent":"Dax kel average","goal":"number","render":"python"}}}
{"text":"def score(entries):\n    \"\"\"Dax kel average.\n    score([2,2]) == 4\n    score([3,3]) == 9\n    \"\"\""}
{"text":"Select rewrite from synthesis_obligations"}
```

The lesson teaches `dax` as square and `kel` as “do the right side first.” It never mentions `average`. The table answer is **16**. The generated function returns `(statistics.mean(a))**2`. The last query shows the rule that determined the order, `kel → $2 $1`.

In a fresh session, swap `sum square` and `square sum` in the lesson. Both Python examples still fit, but the table and the function now return **56/3** on `[2, 4, 6]`. The [integration test](tests/test_rulelab_flow.py) runs both versions and compares their records. [See the measured effects and remaining limits](docs/typed-flow.md).

## Evaluation

The chart shows the [original BBH, bAbI, SCAN, SICK, PAWS and HumanEval samples](docs/evaluation.md).

[![Cawl Inferior and small instruction-tuned language models](docs/assets/benchmarks.png)](docs/assets/benchmarks.png)

[Compare two Cawl builds on the original six benchmark samples](docs/headline-rerun.md).

[Try offline tool calling](docs/tools.md) with a calculator and word counter.

[Inspect Cawl's Python synthesis plans and replay the HumanEval+ comparison](docs/humaneval-plus.md).

[Check how the frozen planner transferred to MBPP+](docs/mbpp-plus.md).

[Follow four Python game requests from lookup to play tests](benchmarks/game_generation/README.md) and [compare retrieval with full Wikipedia articles](benchmarks/wiki-games/README.md).

[Teach Cawl how to rank Python operations and inspect the measured gains](docs/operator-learning.md).

[See how Cawl reached 89/164 HumanEval and 84/164 HumanEval+ passes, including transfer checks](docs/humaneval-growth.md).

[Inspect why the HumanEval gains transferred poorly to MBPP+](docs/transfer-diagnosis.md).

[Try learned, typed relations on tables and Python tasks and compare the new MBPP+ and HumanEval+ results](docs/typed-relations.md).

[Trace how Cawl rejects a coincidental example match and see where paraphrases still fail](docs/semantic-goals.md).

[Test comparison grammar across domains and inspect the 80 HumanEval+ misses](docs/grounded-comparisons.md).

[Inspect repeated verification, reversible pruning and the 87 HumanEval+ passes](docs/semantic-obligations.md).

[Find unresolved phrases even when every word is familiar, then inspect the operations Cawl used](docs/program-construction.md).

[Follow a library definition into the shared grammar and compare frozen results on new wording and EvalPlus](docs/retrieved-grammar.md).

[Walk through HumanEval/72 from a misleading example match to a verified repair](docs/operand-binding.md).

[Inspect how Flow composes typed expressions, including the new table probes and paired EvalPlus results](docs/typed-flow.md).

[Compare JavaScript and Python source facts](docs/javascript-source.md) or [combine HTML with rendered layout](docs/html-world.md).

[Compute over a shared world and learn from feedback](docs/world-programs.md) or [review SWE-bench Verified and cross-modal results](docs/coherent-evaluation.md).

[Trace how Cawl reads Python and proposes patches on SWE-bench Verified](docs/source-traces.md).

[Inspect aliases, data flow, inheritance and behavioral constraints on fresh SWE-bench tasks](docs/semantic-world.md).

[Trace executable Python repairs in the shared world](docs/executable-world.md) and [review the held-out QuixBugs trial](docs/execution-trial.md).

[Plan and verify procedures, index software libraries and assemble reproduction cases](docs/procedures.md).

[Save a plan, check progress and resume after a restart](docs/plan-progress.md) or [see how well Cawl infers workflows from TaskBench requests](docs/language-trial.md).

[Teach the grammar to compose actions and plan around missing evidence](docs/learned-actions.md) or [inspect the paired trials](docs/partial-trial.md).

[Learn prerequisites and effects from transitions](docs/action-semantics.md), [run a complete example](tools/learn_actions_demo.py) or [review the grammar and action results](docs/semantics-trial.md).

[Teach Cawl for one request or learn from tool results during a session](docs/in-context.md) and [see how well rules transfer to new objects](docs/context-trial.md).

[Discover which facts an action needs or changes](docs/action-scope.md) and [compare inferred rules with simulator definitions](docs/scope-trial.md).

[Learn relations from raw terminal output and Python](docs/raw-observations.md) and [compare paired SWE-bench and Terminal-Bench runs](docs/raw-trial.md).

[Learn how a Python edit changes behavior](docs/causal-edits.md), [run a worked example](tools/causal_example.py) or [inspect fresh SWE-bench Live and Terminal-Bench results](docs/causal-trial.md).

[Compare repair hypotheses, inspect array operations and see the xarray replay and fresh SWE-bench results](docs/checked-repair.md).

[Review nine CPU benchmarks for reasoning, math, programming, translation and long context](docs/base-trial.md).

[Ask questions over Simple English Wikipedia](docs/wikipedia.md) and [follow cited facts across articles](docs/wiki-facts.md).

[Keep a shared world across turns](docs/world.md) and [review the image and story benchmarks](docs/world-evaluation.md).

[Ask questions about a scene](docs/spatial.md) or [trace a routing decision and replay the Terminal-Bench pilot](docs/diagnostics.md).

[Review the Terminal-Bench file workflow, first attempts and reruns](docs/terminal.md).

<details>
<summary>PyBot vs. Cawl Inferior</summary>

[![PyBot and Cawl Inferior on 18 capabilities](docs/assets/pybot.png)](docs/assets/pybot.png)

</details>
