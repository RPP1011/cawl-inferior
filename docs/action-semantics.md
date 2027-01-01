# Learning what an action does

An instruction teaches the grammar how to say something. A state transition
teaches Cawl what changes when the action succeeds. A rejected action can
show that a particular condition was necessary. The three kinds of evidence
can come from different sources.

For temporary examples, competing rules and automatic observations from
selected tools, follow the [in-context learning guide](in-context.md).
To inspect which observations can matter and trace tentative answers,
see [learned action scope](action-scope.md).

## Run the complete example

```sh
python3 -BS tools/learn_actions_demo.py
```

[The example](../tools/learn_actions_demo.py) teaches the words `review` and
`send`, and how `after` orders them. It supplies the signatures of `scan` and
`dispatch`, with no prerequisites or effects. The host demonstrates both
actions on a lamp and a parcel. Cawl then receives a new item, a folder.

| Evidence | What Cawl infers |
|---|---|
| Scanning new items changes `new` to `checked`. Scanning fails without `new`. | Scanning needs a new item and changes it to checked. |
| Dispatch succeeds with `checked` and `approved`. Dropping either condition causes rejection. | Dispatch requires both and changes checked to sent. Approval remains in effect. |
| The instruction is “send folder after review folder”. | The learned order is `scan folder` followed by `dispatch folder`. |

The named plan asks for approval. A simulated report supplies it. Independently,
the planner finds the same two actions given only the initial state, the goal
`sent folder`, and the names of the available actions. Inspect the
[trace](../benchmarks/semantics/demo.json) for the demonstrations, witnesses,
grammar reductions, proposed tool and confirmed states. All receipts in this
example are simulated. No tool is executed.

## Teach a minimal operator

Start `python3 -BS src/solve.py`. Each line below is one request.

```jsonl
{"world":{"actions":{"scan":{}},"transitions":[{"id":"observed","action":"scan","before":["available"],"after":["scanned"]}],"action_model":"scan"}}
{"world":{"transitions":[{"id":"rejected","action":"scan","before":[],"applicable":false}],"action_model":"scan"}}
{"world":{"collection":"action_rules"}}
{"text":"Select id in action_evidence where applicable = false"}
{"procedure":{"initial":["available"],"goal":["scanned"],"use_actions":["scan"]}}
```

After the first observation Cawl reports `needs_data`. It knows the observed
addition and removal. It cannot yet tell whether `available` was necessary.
The rejection isolates that requirement. The model now reads as follows.

```json
{"requires":["available"],"adds":["scanned"],"removes":["available"]}
```

A `procedure` simulates a possible sequence. To maintain progress, use the
same object as [a named plan's `create` value](plan-progress.md). Only a
confirmed completion updates the plan. A training transition never changes
the actual world or marks work as completed.

To test the failure path, submit a counterexample and repeat the search.

```jsonl
{"world":{"transitions":[{"id":"counterexample","action":"scan","before":["available"],"after":["available"]}],"action_model":"scan"}}
{"procedure":{"initial":["available"],"goal":["scanned"],"use_actions":["scan"]}}
```

The new observation contradicts the previously inferred effect. The model
reports `conflict` and Cawl requests clarification. Existing plans with that
model cannot begin or complete another step using its invalidated contract.

## Observation contract

* Register action names and optional ordered parameters and tool names via
  `world.actions`. Leave `requires`, `adds` and `removes` empty for actions
  that will be learned. An observation cannot overwrite authored rules.
  Registering actions again replaces the registry **and clears its evidence**.
  Append examples by sending `world.transitions` alone.
* Give each sample a unique `id`, its `action`, a `before` snapshot, and
  the `after` snapshot for a success. For a known precondition rejection, use
  `"applicable":false` and omit `after`. A timeout or unrelated failure cannot
  establish a missing prerequisite. The host must distinguish these cases.
* A list declares a complete snapshot within the modeled vocabulary. All
  unlisted facts in that scope are absent. For incomplete data use an object
  such as `{"present":["checked lamp"],"absent":["sent lamp"]}`. Unreported
  facts remain unknown. Full successful pairs are required for promotion.
* When parameters exist, provide matching `arguments` on every sample. Each
  value is a distinct single token. Exact tokens in facts are replaced with
  their argument variables. For instance, `checked lamp` becomes
  `checked $item` under `{"item":"lamp"}`. Use separate identifiers for
  objects and vocabulary words. Each role needs at least two distinct
  values in complete successes. New arguments must resolve to unique records
  in the declared collection. The transfer test uses previously unseen items.
* Inspect `world.action_model` for candidates, evidence IDs, probes and
  contradictions. Query `action_models` for summary rows, `action_evidence`
  for sample IDs and applicability, `action_rules` for available rules and
  `plan_rules` for instantiated requirements and effects. The registry holds
  up to 64 schemas and 512 observations per session. Existing world table
  size limits also apply.
* A checkpoint retains the exact learned contracts a plan depends on.
  The registry and training data are session-local. After restart, reload the
  same signatures and demonstrations before proceeding. A different model
  requires creating a new plan. No observations are sent to a service.

## Assumptions and limits

The [learner](../src/action_semantics.py) assumes isolated deterministic
transitions, a conjunction of positive requirements, and unconditional add
and delete effects. It intersects successful input states to identify possible
prerequisites. A rejected attempt establishes a requirement if that fact
alone is known absent among the candidates and the other candidates were
present. Unresolved candidates produce requests for additional observations.
Known changes in either direction provide effect witnesses. Contradictory
postconditions or rejections with all candidate inputs present block promotion.

The learner infers the smallest changes it has witnessed. It can miss a
deletion when the fact is absent from every successful input. Correlated,
unobserved variables and unrelated simultaneous changes can lead to incorrect
rules. Variable substitution is syntactic. Repeated examples do not prove
causality. Conditional effects, negative requirements, stochastic outcomes
and arbitrary code execution are outside this model.

[See results, controls, and reproduction commands](semantics-trial.md).
