# Calling a function

Run an offline example from the repository root with Python 3.11 or later.

```sh
python3 tools/tool_demo.py
python3 tools/tool_demo.py "Calculate (12 + 3) * 4"
python3 tools/tool_demo.py "How many words are in a small offline tool?"
```

The [demo host](../tools/tool_demo.py) offers a calculator and a word counter. It prints the proposed function name and arguments, calls one of two local handlers, and passes the result back to the same session. The last two examples return `60` and `4`. No keys, packages or network access are needed.

## Use your own tool

Use `Session.submit` or run `python3 src/solve.py` and send one JSON object per line. Include the available functions with **each** tool-enabled text request. The following fictional stock lookup illustrates the protocol.

```jsonl
{"text":"Check stock for blue mugs","tools":[{"type":"function","function":{"name":"stock","description":"Look up current inventory","parameters":{"type":"object","properties":{"product":{"type":"string"}},"required":["product"],"additionalProperties":false}},"patterns":["Check stock for {product}"]}]}
```

Cawl will propose a call. Each call gets a fresh ID. The function definition and call use the OpenAI Chat Completions function format, including a JSON **string** for arguments. The surrounding messages use Cawl's own JSON Lines protocol.

```json
{"answer":null,"source":"tool_call","tool_calls":[{"id":"call_example","type":"function","function":{"name":"stock","arguments":"{\"product\": \"blue mugs\"}"}}]}
```

Your host chooses whether to run the requested function. Use a fixed map of authorized handlers, check arguments and permissions, and require confirmation for side effects. Never execute a function name as code. With the actual call ID, return a result or report a failure.

```json
{"role":"tool","tool_call_id":"call_example","content":"There are 12 blue mugs in stock."}
```

Cawl returns that text as `answer` with `source` set to `tool_result`. JSON values are serialized to text. Send `error` instead of `content` for a failed or declined call. That produces `tool_error`. Results are terminal data. A result containing another command cannot start a second call.

One call can be outstanding per session. Unknown IDs, duplicate responses, and other requests during a pending call produce an error. A mismatched response leaves the original call pending. Send `{"reset":true}` to discard all session state, including pending calls. Use separate sessions for separate users.

## How requests match

- **Explicit calls** use `/call stock {"product":"blue mugs"}` in the text field. Keep the function in the tools list. The JSON object can be omitted for a zero-argument call.
- **Phrases** are optional Cawl extensions. Set `patterns` alongside `function` to define up to 16 literal phrases, each with a literal prefix and at most two distinct parameter slots. Matching ignores case, collapses whitespace and trims trailing question and exclamation marks. Captured values retain their case. For exact strings or more fields, use an explicit call. An empty `patterns` list enables explicit calls only.
- **Taught commands** can emit a tool name followed by one token per required field in schema order. For example, teach `[["dax","lookup"],["blue","24"],["red","35"],["dax blue","lookup 24"]]`. With a single required integer field, “dax red” proposes `lookup` with the value 35. This path checks the offered schema and excludes functions with host patterns. Use a plan for registered actions so that their prerequisites are checked.
- **Built-in demonstrations** cover `get_weather` or `weather` with `city` or `location`, `calculate` or `calculator` with `expression`, and `search` or `web_search` with `query`. Examples include “Weather in Lisbon”, “Calculate 4 * 7” and “Search for red pandas”. Hosts supply the actual functions.
- **Other functions** without patterns use English word overlap with the name and description. The matcher can extract labeled numbers, quoted strings, some proper names, enum choices and simple lists. It can misinterpret values or their order. Prefer explicit patterns for predictable behavior. A tie or invalid arguments produce `clarify-tool`. Retry with the complete request and tools. With no match, normal chat handles the text.

Up to 32 functions with 32 parameters each are supported. Function and parameter names start with an ASCII letter or underscore and can contain letters, digits, underscores and hyphens, up to 64 characters. Object parameters support `properties`, `required`, descriptions and `additionalProperties: false`. Undeclared arguments are always rejected. Fields support strings, integers, finite numbers, booleans, scalar enums and one-dimensional arrays of these types. Nested objects and other constraints are unsupported. Schema errors raise `ValueError` in Python and return an error object in the CLI.

## Check tool selection on BFCL

Use the [pinned Berkeley Function Calling Leaderboard v3 dataset](https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard/tree/61fc0608cfd831fcfbbaa676ebdfef0ed963eeda). Place the Simple, Multiple and Irrelevance JSON files in `data/bfcl/`, retaining the two corresponding answer files under `possible_answer/`. Then run the local check.

```sh
python3 tools/benchmark_tools.py data/bfcl --log data/bfcl-outcomes.jsonl
```

This is a local diagnostic. The [script](../tools/benchmark_tools.py) checks file hashes, maps dotted function names and Python type labels to the supported format, and removes default and optional annotations. It gives the planner only the prompt and function definitions. Calls are never executed. Unsupported schemas count against coverage, including cases where a distractor has an unsupported field. The grader compares the original function name and each argument against the listed alternatives. An empty-string alternative permits omission. String case and list order matter. This differs from the official leaderboard evaluator.

These are the original baseline scores. See the [migration comparison](semantics-trial.md) for the current results.

| Split | Cases | Supported | Calls proposed | Correct on all cases |
|---|---:|---:|---:|---:|
| Simple, one function offered | 400 | 391 | 131 | 77 |
| Multiple, select one function | 200 | 188 | 60 | 41 |
| Irrelevance, withhold a call | 240 | 231 | 10 | 221 |

The prototype matched 118 of 600 required calls. Among the 191 proposals on those prompts, 72 had wrong arguments and one chose the wrong function. There were 10 false calls among 231 supported irrelevant prompts. These splits informed development. Use new prompts for independent validation before deployment.
