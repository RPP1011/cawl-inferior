# Standard operating procedures and Python libraries

A procedure describes what has to be true before a step, what becomes true
afterward and what stops being true. The same planner works over a delivery,
a data review, or a Python reproduction. It can read a current
world query as evidence. No action name is dispatched to a shell or remote service.

## Try a shipment review

Start `python3 -BS src/solve.py` and paste each request on its own line.

```jsonl
{"world":{"observe":{"payments":[{"amount":10}]}}}
{"procedure":{"initial":["loose"],"checks":{"paid":{"program":{"from":"payments","op":"sum","field":"amount"},"equals":10}},"goal":["dispatched"],"steps":["Dispatch when boxed and paid. Add dispatched. Remove boxed.","Seal when inspected and loose. Add boxed. Remove loose.","Inspect when loose. Add inspected."]}}
{"text":"Select action in procedure_steps"}
{"text":"Select origin in procedure_links where step = 3 and fact = boxed and relation = requires"}
{"world":{"collection":"procedure_inputs"}}
```

The result is `Inspect`, `Seal`, `Dispatch`. Step 2 establishes `boxed`, and
the payment observation supplies `paid`. The order in the request is immaterial.
Replacing the payment collection with an empty list causes a fresh run to fail
its payment check. An absent collection gives `unknown`. Neither can unlock the
step. Simulating dispatch does not change the real payment or shipping state.

The short sentence form is controlled English. To use arbitrary fact names,
provide a structured step such as
`{"name":"Seal","requires":["inspected","loose"],"adds":["boxed"],"removes":["loose"]}`.
Forbid a transition by requiring positive evidence, for example `approved`.
A missing fact never counts as evidence of a negative. State any mandatory
sequence or safety condition in the prerequisites. Unneeded steps may be skipped.

* Add `"replay":["Inspect","Seal","Seal"]` to validate a proposed sequence.
  Here the repeated step is blocked because the first seal consumed `loose`.
  A goal can be reached without steps. An empty plan differs from a null answer.
* The result includes the chosen transitions, supporting step numbers, measured
  checks, missing facts and number of states retained. Origin 0 denotes initial
  evidence, and −1 means absent. The three `procedure_*` collections in the example
  hold the latest simulation and are invalidated on the next staged world update.
* Checks use scalar `count`, `sum`, `min` or `max` programs over existing collections,
  including tool observations, library records, and spatially grounded entities.
  A check cannot depend on its own simulation. Measured facts are read-only.
* The supplied actions are already instantiated. Search uses a relaxed planning
  graph to prioritize states, then applies and replays all removals. It can return
  a longer plan than necessary. A `budget` outcome means search stopped early.
  The default limit is 4,000 retained states. Procedures accept up to 4,096 steps,
  128 goals and 32 checks. Returned plans and replays have at most 128 steps.
  Normal 512-row and 64 KiB limits on each world collection still apply.
* [Read the transfer tests](procedure-trial.md) for the controlled benchmark and limits.

## Index an installed Python environment

```sh
python3 -BS tools/index_libraries.py --site /path/to/site-packages
```

This offline CLI builds `data/libraries.db` from a single wheel installation root.
Use repeated `--name` filters to select distributions or `--output` to save another
snapshot. The builder refuses to overwrite an existing file. Use the default
catalog location with `src/solve.py`. A downloaded catalog can be placed there
without installing the packages. The bundled reader uses the standard library.

1. The indexer reads each distribution's `.dist-info/METADATA` and `RECORD`.
   It preserves package name, version and requirement text, dropping direct URL
   details. A requirement can be optional, conditional or incompatible with the
   indexed version. No dependency solver is involved.
2. It parses recorded `.py` files as syntax, storing module paths, definitions,
   methods, signatures, one-line doc summaries, assignments, import aliases,
   line numbers and SHA-256 source digests. The distribution name can differ
   from the import name. It never imports the target packages.
3. The read-only query follows unambiguous top-level re-exports, including
   relative aliases. Cycles, conflicting definitions and unknown symbols remain
   explicit. The source adapter links simple unshadowed imports and dotted calls.
   A matching definition can still fail at runtime.
4. Only the selected rows enter the world. A new source replaces the old slice.
   The catalog on disk is independent of a session reset.

```jsonl
{"world":{"source":{"path":"app.py","text":"import requests as http\nfrom yaml import safe_load as read\ndef parse(url):\n    return read(http.get(url).text)\n"},"library":{"lookup":["requests.Session.get","requests.nonexistent_api"]},"collection":"api_calls"}}
{"text":"Select version in libraries where package = requests"}
{"text":"Select definition in api_calls where name = http.get"}
{"world":{"collection":"apis"}}
{"world":{"collection":"dependencies"}}
{"procedure":{"checks":{"linked":{"program":{"from":"api_calls","op":"count","where":[["status","=","resolved"]]},"equals":2}},"steps":["Review when linked. Add reviewed."],"goal":["reviewed"]}}
```

This only inspects source. It never requests the URL. In the [local build](../benchmarks/procedures/library.json)
the Requests 2.34.2 alias reaches `requests/__init__.py` line 171 and
`requests/api.py` line 74. `yaml.safe_load` belongs to PyYAML 6.0.5. A seven-name
spot check verified each definition against the original file and line. The
missing name stayed unknown. Run `python3 -BS tools/audit_library.py /path/to/site-packages`
to repeat that check on a matching environment.

The catalog covers the local SWE-bench tooling environment. It contains 74
distributions, 4,753 module records, 9,026 classes, 27,421 functions, 51,693
methods and 657 requirement declarations. Definitions include private names
and repeated names. Twenty-four file paths with non-identifier components were
skipped. Native extensions, stub files, runtime modifications, instance type
inference, implicit namespace behavior and arbitrary imports remain outside the
index. Shadowing can suppress a valid link. It does not specify the packages
installed in a benchmark repository's container.

## Build calls from a reproduction

Use the [isolated execution setup](executable-world.md) before running this example.

```jsonl
{"reproduce":{"source":{"path":"core/sort.py","focus":"ordered","text":"def ordered(values, size=None):\n    values.sort()\n    return values\n"},"script":"from core.sort import ordered as run\nxs = [3, 1, 2]\nn = 1\nys = [4, 3, 2]\nexpected = [1]\nassert run(xs, size=n) == expected\nassert run(ys, size=2) == [2, 3]\nassert run(xs, size=0) == []\nassert run(xs) == [1, 2, 3]","issue":"Preserve the original list. Return a copy."}}
{"text":"Select action in procedure_steps"}
{"text":"Select rule in branches where status = selected"}
```

The adapter reads the target import as a binding to the supplied source and
uses the same planner to order literal fixtures and assemble calls. Assertions
become input and expected-value records. Only the target function and candidate
edits run in Docker. The setup script itself never runs. This example selects
`copy_then_prefix`. Literal fixtures must have unique names and precede references.
No setup calls, arbitrary imports, package installation or external effects are
supported. This is a controlled reproduction interface. The earlier 1,542-report
SWE-bench scan has not been regraded as an end-to-end repair run.
