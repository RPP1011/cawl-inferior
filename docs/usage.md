# Run Cawl Inferior

Use Python 3.11 or later from the repository root. The demo needs only the standard library and runs offline.

```sh
python3 demo.py
python3 src/chat.py
```

In chat, try `Nora went to the garden. Nora went to the kitchen. Where is Nora?` Type `/trace` to inspect the last decision, `/reset` to start over, or `/exit` to quit.

## Call a tool

Run `python3 tools/tool_demo.py` to try the calculator and word counter. See [tool calling](tools.md) for the JSON protocol, custom function definitions and benchmark results.

## Teach a rule

Run `python3 src/solve.py` and enter one JSON object per line. The same process remembers the examples.

```jsonl
{"teach":[["dax","R"],["zup","B"],["dax twice","R R"]],"run":"zup twice"}
{"run":"dax twice"}
{"reset":true}
```

The first answer is `B B`. The response includes a grammatical rule and the sequence of operations that produced the answer. If two rules fit, a response can include a `clarify` question. Supply its answer through `teach` with `"extend":true` as in [the demo](../demo.py). To let the system pick examples, send a list of commands under `pool`, then a `reply` for each `ask`.

## Other requests

```jsonl
{"understand":"Mary has 5 apples. She buys 2 more apples. How many apples does Mary have?"}
{"examples":[[["3","4"],"7"],[["2","6"],"8"],[["1","2"],"3"],[["6","7"],"13"]],"rows":[["5","7"]]}
{"text":"def total(values):\n    \"\"\"Return the sum of all the numbers.\n    total([2, 4]) -> 6\n    total([5, 9]) -> 14\n    \"\"\""}
```

These return `7`, the formula `(x1 + x2)` with result `12`, and a Python function. Inspect generated source before running it. This is a local research tool for trusted inputs.

## What fits in 374 KB?

[The manifest](../benchmarks/core.sha256) covers 337,699 bytes of Python and 36,290 bytes of rule tables. The core includes grammar induction, teaching, event tracking and quantitative reasoning. The rules constrain which operations the system can discover. For example, the grammar learner can combine, reorder and repeat fragments.

The source tree also includes the chat router, spreadsheet solver, Python synthesizer, semantic learner, resource builders and evaluation tools. The demo exercises the core and additional solvers. The reference semantic configuration used 26.05 MB in total. The full research configuration including local retrieval and PyBot used 2.10 GB. These are uncompressed file sizes, excluding Python, build inputs and evaluation data.

See [optional resources](resources.md) and [benchmark protocols](evaluation.md).
