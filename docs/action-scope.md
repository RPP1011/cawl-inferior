# Discovering which observations matter

Declare `"scope":"learned"` to learn from complete states without declaring
which objects matter. Cawl still needs an action name and the roles of its
arguments. It learns from observed transitions. The grammar can name and
compose those actions using separate demonstrations.

Run `python3 -BS tools/scope_demo.py` for a [worked example](../tools/scope_demo.py)
and compare the [saved trace](../benchmarks/scope/demo.json). The example
uses fictional observations. It performs no external action.

## Try it

Start `python3 -BS src/solve.py` from the repository root. Paste each line
as a separate request.

```jsonl
{"world":{"actions":{"scan":{"parameters":[{"name":"item","from":"items","field":"id"}],"scope":"learned"}},"transitions":[{"id":"a","action":"scan","arguments":{"item":"lamp"},"before":["ready lamp","open hub","tag red"],"after":["done lamp","busy hub","tag red"]},{"id":"b","action":"scan","arguments":{"item":"box"},"before":["ready box","open hub","tag blue"],"after":["done box","busy hub","tag blue"]},{"id":"c","action":"scan","arguments":{"item":"box"},"before":["open hub"],"applicable":false}],"action_scope":"scan"}}
{"world":{"predict_action":{"action":"scan","arguments":{"item":"folder"},"before":["ready folder"]}}}
{"world":{"transitions":[{"id":"d","action":"scan","arguments":{"item":"lamp"},"before":["ready lamp"],"applicable":false}],"action_scope":"scan"}}
{"world":{"predict_action":{"action":"scan","arguments":{"item":"folder"},"before":["ready folder"]}}}
{"world":{"predict_action":{"action":"scan","arguments":{"item":"folder"},"before":["ready folder","open hub","tag green"]}}}
{"text":"Select writes in action_models where action = scan"}
```

Initially the folder is ready and the hub is closed. The confirmed answer
is `unknown`. Readiness explains every observed rejection so far. The
conditional forecast assumes that readiness alone suffices and predicts
success. That forecast is wrong. Observation `d` isolates the missing
requirement, and Cawl now rejects the same request.

The hub never appeared as an argument. The learned rule needs `open hub`
and `ready $item`, removes both, and adds `busy hub` and `done $item`.
The last query returns four writes. With the hub open, Cawl also estimates
that the unfamiliar green tag persists. The demo later shows a change to
one tag and checks that Cawl withdraws that estimate for other tags.

## Read the trace

| Field in `world.action_scope` | Interpretation |
|---|---|
| `reads.possible` | Facts consistent with all successful inputs. Null until a complete successful pair exists. |
| `reads.required` | Each rejection cited for a fact found that fact absent with every other candidate present. |
| `reads.excluded` | A success where a fact was absent rules it out as an unconditional positive requirement. |
| `reads.minimum` | If present, the individually demonstrated prerequisites already account for every rejection. Other prerequisites may still exist. |
| `writes` | Observed additions and removals with the IDs of the changes. |
| `persistence` | A fact that stayed true in one successful example and stayed false in another supports copying similar facts. |
| `changed_patterns` | A witnessed change anywhere in the pattern prevents such copying. |

A pattern keeps the predicate, bound argument positions, order and equality
of the other objects. For example `route lamp east` becomes `route $item ?0`
when the item is a lamp. `route east lamp` has a different pattern.
The learner never needs the meaning of the words `route` or `east`.
It checks the original binding before counting a fixed object as absent.
If a new argument coincides with a fixed object that the rule changes,
Cawl withholds the prediction and requests clarification for plans.

The shared `action_models` collection also exposes `required_reads`,
`possible_reads`, `excluded_reads`, `writes` and `persistent_patterns` for
learned scopes. The [watched tool adapter](in-context.md) supplies the same
kind of evidence using selected boolean fields. A watch cannot reveal a
dependency outside its readback. Use full `world.transitions` for cross-object
observations, or `context.transitions` to test a hypothetical example.

## What the caller can rely on

* `applicable`, `after` and `certain` keep the ordinary agreement checks.
  Null values denote unresolved predictions.
* `estimated_after` is a separate whole-state estimate when applicability
  is known and all remaining uncertain effects have persistence witnesses.
  Inspect `assumptions` for the individual facts, patterns and example IDs.
  A new predicate with no support stays unresolved.
* `minimal_forecast` is a conditional answer when applicability is unknown.
  It requires different complete successes and at least one demonstrated
  prerequisite. The demonstrated set must explain every rejection, and
  every demonstrated prerequisite must hold in the query. The remaining
  missing candidates appear in `unverified`. The conditional `after` can
  still be null. Partial queries never receive either estimate.
* Neither estimate can promote a rule or complete a plan. The planner
  retains its existing [promotion checks](action-semantics.md) and uses
  the smallest witnessed changes. This planning convention can miss
  unobserved effects. If later evidence changes a promoted contract, an
  affected active plan is blocked.

Names and fact boundaries come from the caller. Use a single token for
each object and separate predicate names from object names. Keep a complete
snapshot within the modeled vocabulary, or declare explicit partial
knowledge. Only positive prerequisites and deterministic unconditional
changes are modeled. Hidden state, coincident changes, and a constant that
is always hidden behind a variable can mislead the learner. There is no
guarantee that an observed correlation is causal.

[See the paired tests, the wrong guesses and the rule audit](scope-trial.md).
