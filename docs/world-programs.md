# Computing over a shared world

Cawl can now follow a parcel through a handoff, locate it on a map, look up its weight and use the result in a file operation. The [session world](../src/shared_world.py) owns the scene, story interpreter, grammar notebook, named collections, saved programs, learning feedback and latest file attempt. A query reads the current state each time.

## Try a handoff

Run `python3 -BS src/solve.py` from the repository root. Paste the following lines in order. The first total is 4. After the handoff the answer is 0. Moving Eli to the depot puts both records to the left of the hospital and the same program returns 11.

```jsonl
{"world":{"scene":{"instances":[{"concept":"star","position":[2,0]},{"concept":"square","position":[4,1]}]},"facts":"The star marks the depot. The square marks the hospital. Mira is at the depot. Mira took the parcel. Eli is at the hospital."}}
{"world":{"observe":{"orders":[{"item":"parcel","qty":4},{"item":"eli","qty":7}]}}}
{"world":{"program":{"from":"orders","where":[["item","left","hospital"]],"op":"sum","field":"qty"},"save":"dispatch","expect":4,"python":true}}
{"world":{"facts":"Mira gave the parcel to Eli.","program":"dispatch"}}
{"world":{"facts":"Eli went to the depot.","program":"dispatch"}}
{"text":"Sum qty in orders where item is left of hospital"}
{"world":{"collection":"entities"}}
{"world":{"inspect":true}}
```

The [program interpreter](../src/world_program.py) returns each operator's inputs, output type and observation. `groundings` shows the specific holder, place, legend and visual object used for each spatial operand. `evidence` lists paths in that revision, including all scanned rows. A change to the map rebinds every name. Use names in saved plans because visual instance numbers are local to one scene.

Queries can also come from the existing `teach` and `world.run` grammar. For example, teach `[["weigh","Sum qty in orders where item is left of hospital"]]` and send `{"world":{"run":"weigh"}}`. Ordinary chat only consults the world for supported questions. Use explicit `world.facts` or `world.observe` to assert new evidence. The one-shot `scene` and independent story interfaces retain their isolation.

## Learn a program

Continue the dialogue above. The first example admits four programs consisting of count or sum, with or without the proposed spatial restriction. The second observation alone is a probe. Supplying its expected result then selects the filtered sum. Cawl can replay this on new records, and a subsequent move changes the result to 7.

```jsonl
{"world":{"observe":{"orders":[{"item":"parcel","qty":1}]},"learn":{"from":"orders","where":[["item","left","hospital"]],"fields":["qty"]},"save":"load","expect":1}}
{"world":{"facts":"Mira went to the hospital.","observe":{"orders":[{"item":"parcel","qty":4},{"item":"mira","qty":7}]},"learn":"load"}}
{"world":{"learn":"load","expect":4}}
{"world":{"facts":"Eli went to the hospital. Mira went to the depot.","program":"load","python":true}}
{"world":{"collection":"feedback"}}
```

[Search](../src/world_learning.py) enumerates subsets of up to four supplied predicates and a count or a sum over one of at most three supplied fields. Each candidate runs on the observed world with a fixed evaluator. A contradiction or missing evidence preserves the previous hypotheses. A tie leaves the program unavailable. Only an explicit `learn` request with `expect` narrows the set. An `expect` on a normal program only checks the result. A unique survivor is evidence within this small search space and can still fail on new data. There is no global training or automatic promotion across sessions.

## Data and effects

| Collection | Evidence |
|---|---|
| `objects`, `places` | Current visual detections and text-to-marker bindings |
| `events`, `entities` | Chronological event frames and current containment, ownership and location |
| `rules`, `feedback` | Taught examples and accepted program constraints |
| User-defined names | Explicit records or a matched tool response |
| `goals`, `operations`, `artifacts` | Latest terminal attempt, ordered tool receipts and verified file metadata |
| `output`, `buckets` | Latest verified flat table and compact category/date counts when available |
| `sources` | Ranked candidate files from the Python source adapter |

* Use `{"world":{"collection":"orders"}}` to read a collection. `inspect` shows available fields, origins, programs, search sizes, the latest computation and terminal history for one attempt. Named observations replace the entire collection. Staged updates are validated before publication. World clearing retains the taught grammar. A session reset clears everything, including any pending call.
* [Collections](../src/world_data.py) allow up to 16 user names and 512 flat rows per table, with 24 scalar fields per row and a total of 64 KiB per table. Names use lowercase letters, digits and underscores with a leading letter. Missing evidence returns `unknown` for a query. An observed empty collection has count and sum zero. Detection counts describe the reader's output, which can miss real objects.
* Use `count`, `sum`, `min`, `max` or `select` with up to eight sequential comparisons. Filters support `=`, `!=`, `<`, `>`, `<=`, `>=`, `left`, `right`, `above` and `below`. Comparison types must agree except for integer/float pairs. Unknown field values and ambiguous spatial references stop evaluation. The optional Python rendering defines `compute(rows, positions)` for validated inputs and the returned coordinate mapping. The interpreter runs fixed operators. It never executes submitted source.
* Add `"remember":"orders"` to an ordinary [tool request](tools.md) to retain a matched successful reply. Return a flat object, a list of records, or scalar values. Values remain data. Only ask to remember non-sensitive data. Unnamed arbitrary replies are transient.
* After the first example, `{"terminal":{"program":"dispatch","expect":11,"output":"/app/total.json"}}` requests a new file from the [file host](terminal.md). A missing input or failed condition prevents the write. A `.py` destination requests a Python rendering. Readback confirms bytes only. Failed attempts can leave a file if creation succeeded before verification. The next attempt replaces the prior terminal views. Raw input files are never stored in them. CSV and TSV fields use the existing numeric conversion rules.
* For a log report, replay any entry in `terminal.report_plans` as `world.program` over the observed `buckets`. Oversized tables stay unavailable. A later terminal attempt replaces these views. Save important inputs as named observations for longer workflows.

The model is session-local. It does not automatically extract facts from arbitrary prose, infer a complete program from a repository issue, or run model-generated code. See [the benchmark report](coherent-evaluation.md) for limits and reproduction.
