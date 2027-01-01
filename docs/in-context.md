# In-context learning in Cawl

Cawl can use examples for a single answer and learn action rules from
selected tool results during a session. The learned grammar interprets
the instruction. The shared world supplies objects, action evidence and
plans. These are inspectable symbolic updates. No weights change.

Run `python3 -BS tools/context_demo.py` from the repository root for a
[complete example](../tools/context_demo.py). The [saved trace](../benchmarks/context/demo.json)
uses simulated tool replies and replaces random call IDs with stable labels.

## Change the meaning of a command for one request

Start `python3 -BS src/solve.py`. Paste one JSON object per line.

```jsonl
{"teach":[["dax","old"]]}
{"context":{"teach":[["dax","inspect"],["mip","seal"],["zor","dispatch"],["dax aba mip","seal inspect"]]},"procedure":"zor aba dax"}
{"context":{"teach":[["dax","inspect"],["mip","seal"],["zor","dispatch"],["dax aba mip","inspect seal"]]},"procedure":"zor aba dax"}
{"run":"dax"}
```

The two temporary plans are `["inspect","dispatch"]` and
`["dispatch","inspect"]`. The final answer is `old`. Only one demonstration
changed between the plans. Neither teaching set contains the test command.

`context` starts from the current session. Its `teach` examples temporarily
replace the grammar. Use `"extend":true` inside `context` to include earlier
examples. It can also supply `actions`, `transitions`, `facts`, `observe` or
`scene` geometry. Supplying `actions` replaces the local registry and evidence.
To add evidence to an existing action, send `transitions` alone.

Choose one `run`, `procedure`, `plan` creation, `text` with optional `tools`,
or a single read-only `world` query. Tool calls become proposals without
live IDs. No new plan is saved to memory or SQLite. A live pending tool call
must be resolved first. Temporary plans and predictions never complete steps.

## Keep several explanations

```jsonl
{"world":{"actions":{"release":{}},"transitions":[{"id":"delivered","action":"release","before":["paid","local"],"after":["sent"]},{"id":"blocked","action":"release","before":[],"applicable":false}],"hypotheses":"release"}}
{"world":{"predict_action":{"action":"release","before":["paid"]}}}
{"context":{"transitions":[{"id":"outside","action":"release","before":["paid"],"after":["sent"]}]},"world":{"predict_action":{"action":"release","before":["paid"]}}}
{"world":{"predict_action":{"action":"release","before":["paid"]}}}
```

Three possible rules remain after the first line. Release could require
payment, locality or both. Cawl suggests looking for an attempt where only
one of these facts holds. It never performs that experiment itself. The next
three statuses are `unknown`, `applicable`, `unknown`. The temporary example
resolves this question only for that request.

* `world.hypotheses` gives candidate inputs, necessary facts, rejection
  constraints and a `distinguishing` observation. For up to ten candidates,
  it counts all sets allowed by those constraints and displays up to eight.
  It chooses a single fact that splits those sets as evenly as possible.
  Above ten it keeps symbolic constraints, gives a possible observation
  and leaves `count` null. A suggested state may be unreachable.
* `world.predict_action` returns applicability and evidence IDs. A rejected
  input also rules out its subsets under positive prerequisites. A complete
  successful example bounds the possible prerequisites. A rejection adds
  a constraint only when the missing candidates are explicitly absent.
  Unknown values never establish individual prerequisites.
* Each observed fact can stay unchanged, become true or become false.
  The forecast reports `certain` and `uncertain` values. A complete `after`
  requires a complete input and agreement on every modeled fact. Lists are
  complete snapshots. Use `{"present":["paid"],"absent":["sent"]}` for
  partial knowledge. Conflicting evidence blocks further forecasting.
* `world.action_model` shows which rules have enough evidence for planning.
  A prediction alone cannot promote a rule. The planner uses the smallest
  witnessed changes once the prerequisites and parameter variation checks
  pass. A forecast may still withhold an effect on a previously unseen input.
  See the [action assumptions](action-semantics.md).

## Learn from a tool while working

The host chooses what Cawl may learn from. This example declares the
signature, two boolean state fields and one boolean applicability field.

```jsonl
{"world":{"actions":{"scan":{"tool":"try_scan","parameters":[{"name":"item","from":"items","field":"id"}]}},"watch":{"scan":{"from":"items","fields":["available","scanned"],"outcome":"accepted"}},"observe":{"items":[{"id":"lamp","available":true,"scanned":false}]}}}
{"text":"/call try_scan {\"item\":\"lamp\"}","tools":[{"type":"function","function":{"name":"try_scan","parameters":{"type":"object","properties":{"item":{"type":"string"}},"required":["item"]}}}],"remember":"items"}
```

The host handles the proposed call. Substitute the returned call ID in
the following simulated response.

```jsonl
{"role":"tool","tool_call_id":"CALL_ID","content":{"id":"lamp","available":false,"scanned":true,"accepted":true}}
{"world":{"hypotheses":"scan"}}
```

The learner pairs the matching key in the prior table with the new record.
The first observation establishes a change from `available lamp` to
`scanned lamp`. It still cannot tell if availability was required. The demo
adds a second success on a crate and a rejected attempt on an unavailable
lamp. The resulting rule needs `available $item`, removes it and adds
`scanned $item`. Cawl uses that rule with a temporary word `review` and
a new item `folder` to propose `try_scan(folder)`.

Use this adapter only for trusted, isolated attempts. Each readback replaces
the named collection. Supply a fresh baseline whenever the state may have
changed elsewhere. The tool name, `remember` collection and parameter keys
must match. All parameters must refer to the same collection. Use distinct
single-token string arguments. The observed booleans must describe the whole
state relevant to the call. The host is responsible for that assumption.

`accepted:true` means applicable, including a successful no-op.
`accepted:false` means a known prerequisite rejection with unchanged fields.
Report a timeout or unrelated failure with `error`. Missing values, ambiguous
rows, mismatches and changed rejections cannot train a rule. An error or a
watched call without the requested readback makes the old baseline stale.
Inspect `learning` on the reply for the recorded ID or reason for skipping.

Use `{"world":{"watch":{}}}` to disable capture. Once examples exist, register
the signatures again to change a watch contract or restore a removed one.
Registration clears all action examples and watches. Session reset also
forgets them. Named-plan storage does not persist the training history.

## Share experience across objects

Bind object values to parameters using `arguments` in each example and
prediction. Transfer to a fresh binding requires two distinct values in
complete successes for every role. For tasks with unrelated background
objects, a signature may declare `"scope":"arguments"`. Write facts as
`predicate object1 object2` and use separate names for predicates and objects.

For example, with `item=lamp`, the facts `available lamp` and `online` are
local. The facts `available crate` and `linked lamp crate` are outside scope.
Cawl assumes these other facts have no bearing on applicability and stay
unchanged. It rejects an observed outside change. It cannot detect every
hidden dependency. Omit the scope declaration if this assumption is unsafe.

To learn from full states and get separate, explicitly labeled estimates,
use [learned action scope](action-scope.md). This can capture fixed objects
outside the arguments, including both requirements and side effects.

[Read the passive benchmark and controls](context-trial.md).
