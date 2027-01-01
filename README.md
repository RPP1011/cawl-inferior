[English](README.md) · [简体中文](README.zh-CN.md)

[![Open the Cawl Inferior source folder with Guilliman](docs/assets/cover.png)](src/)

# introducing Cawl Inferior.

our first purely heuristic language system with a [374 KB core](docs/usage.md). it learns grammars, tracks events, solves word problems and writes Python.

on our [BBH, bAbI, SCAN, SICK, PAWS and HumanEval tests](docs/evaluation.md), it beat SmolLM-360M, SmolLM2-360M and Qwen2.5-0.5B.

[![Cawl Inferior and small instruction-tuned language models](docs/assets/benchmarks.png)](docs/assets/benchmarks.png)

[Compare two Cawl builds on the original six benchmark samples](docs/headline-rerun.md).

[Try offline tool calling](docs/tools.md) with a calculator and word counter.

[Inspect Cawl's Python synthesis plans and replay the HumanEval+ comparison](docs/humaneval-plus.md).

[Check how the frozen planner transferred to MBPP+](docs/mbpp-plus.md).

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
