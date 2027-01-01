# Learning conditional edits in the shared world

Cawl can test the effect of replacing one Python expression while holding
the inputs fixed. It can reuse an edit in a new function when evidence
supports the transfer. The effect is local to the expression and observations.
A matching expression in a stack trace is a lead, not proof that it caused
the bug. The [fresh paired trial](causal-trial.md) measures how often the
feature was usable.

## Learn from expected outputs

Run `python3 -BS tools/causal_example.py` from the repository root. The
[recorded example](../benchmarks/causal/example.json) includes each rejected
alternative and both replayed calls. The following requests also work one
per line in a single `python3 -BS src/solve.py` process.

```jsonl
{"world":{"interventions":[{"before":"a - b","examples":[{"inputs":{"a":9,"b":0},"expect":9},{"inputs":{"a":9,"b":3},"expect":12},{"inputs":{"a":9,"b":-4},"expect":5},{"inputs":{"a":1,"b":0},"expect":1}]}],"collection":"causal_rules"}}
{"text":"Select expression in causal_hypotheses where failures = 0"}
{"repair":{"issue":"assert total(40, 6) == 46\nassert total(20, 0) == 20","files":{"cost.py":"def total(base, tax):\n    return base - tax\n"},"discover":true,"causal":true}}
{"world":{"collection":"causal_checks"}}
```

The demonstration supplies no replacement. Cawl tries single-expression
alternatives from the existing edit grammar. Addition is the only candidate
to fit all four outputs. Cawl stores the change with positional variables
(`v0 - v1` becomes `v0 + v1`) and a condition separating the two examples
that changed from the two controls that did not. Here the second input was
nonzero in both changed examples.

The new function binds `base` and `tax` to those slots. The proposed edit
changes `total(40, 6)` from 34 to 46 and preserves `total(20, 0)` at 20.
A different intended behavior could match the same four examples. No
inference here guarantees correctness outside the observed domain.

## Learn directly from an intervention

When both sides of an edit are known, supply matched inputs instead of
target values. This short example isolates the effect of admitting the
boundary in a comparison.

```jsonl
{"world":{"interventions":[{"before":"x < y","after":"x <= y","inputs":[{"x":2,"y":2},{"x":2,"y":3},{"x":3,"y":2},{"x":3,"y":3}]}],"collection":"causal_trials"}}
```

In both teaching modes Cawl requires distinct inputs, at least one changed
result, a preserved control, and a pair of changed and preserved observations
that differ in only one input. Exactly one predicate in the feature vocabulary
must distinguish all observed changes from the controls. Predicates include
nullness, truth, emptiness, missing keys, bounds and operand equality.
Underdetermined edits or conditions fail without updating the session.

An explicit `world.interventions` batch replaces previous causal rules. Use
`context.interventions` with a read-only query to inspect temporary lessons.
A fresh repair with `causal` enabled and no prior lessons uses the eight
default experiments in [causal_edits.py](../src/causal_edits.py). Four use
the comparison grammar. Four supply hand-authored alternatives for default
selection, mapping lookup, length and division. Their effect conditions
are measured. The model does not invent the operation vocabulary.

## Learn from an isolated execution

With Docker and the [execution image](executable-world.md) installed, try the
next two requests in a fresh session.

```jsonl
{"experiment":{"source":{"path":"account.py","focus":"amount","text":"def amount(credit, gift):\n    return credit - gift\n"},"cases":[{"args":[8,0],"expect":8},{"args":[8,2],"expect":10},{"args":[4,0],"expect":4},{"args":[4,-2],"expect":2}],"causal":true}}
{"repair":{"issue":"assert subtotal(90,13) == 103\nassert subtotal(16,0) == 16","files":{"other.py":"def subtotal(parts, fees):\n    return parts - fees\n"},"causal":true}}
```

The existing sandbox searches for a patch. Once it selects a whole return
expression, the primitive interpreter must reproduce both measured behaviors
on every input, with no observed input mutation. A successful transfer
appends a rule and its paired trials to this session. Check `trace.transfer`
for a reason when transfer is skipped. The separate `learn` switch still
updates only the older preference counts. Reset the session to discard
learned values. Use nonsensitive examples because the tables retain inputs.

## Inspect the evidence

| World collection | Contents |
|---|---|
| `causal_hypotheses` | Grammar candidates, failure counts and first counterexample for output-only lessons |
| `causal_rules` | Normalized expressions, distinguishing condition, changes, controls and contrasts |
| `causal_trials` | Paired before and after outcomes and a matched control index when available |
| `causal_sites` | File, scope, line, rule, variable bindings and evidence status |
| `causal_checks` | Actual issue assertions evaluated before and after a prospective change |

Repair is opt-in. In the original trial at `75a1685`, static rules had
priority. The current [checked repair path](checked-repair.md) compares
their proposals with learned and array edits before selecting any diff.
The reader accepts simple assertions, including local variables and
some stateless methods. The primitive evaluator
interprets simple return expressions and two-way return branches. The
supported operations include comparisons, arithmetic on bounded numbers,
Boolean selection, indexing, dictionary lookup and length. Neither issue
text nor repository code executes on the host.

Cawl needs a failing assertion that changes as predicted, at least one
other assertion that already passed, no regression among accepted examples,
and one unique diff. Incomplete searches decline to edit. A matching
exception in a traceback can link to a simulated trial but cannot supply
an expected value. The intervention model does not cover arbitrary
object state, external libraries, long execution paths or side effects.

The two disposable Harbor agents additionally inspect visible Python files
when the normal file workflow stops without writing. They can replace one
observed file below `/app` only after checking its digest, compiling the
edited source and verifying readback. This adapter is for isolated benchmark
containers. The ordinary `repair` API only returns a diff.
