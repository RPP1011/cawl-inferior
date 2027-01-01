# Learning which facts matter

## Protocol fixed before measuring task 15

Use Pyperplan task 15 in Blocks, Gripper, Logistics, Miconic, Movie and
Satellite. Reuse the [chronological sampler](context-trial.md). For each
domain, evaluate the final 128 attempts of a 384-attempt walk after seeing
the first 0, 16, 64 or 256 attempts. Pass the actual state before each
attempt. Freeze the prefix throughout evaluation.

Use the same opaque vocabulary and sharing in all conditions. The learner
gets the action symbol, its ordered argument roles and values, and full
propositional observations with predicate and object boundaries. No goals,
operator definitions, probes, relevance labels or evaluation outcomes are
available during learning. Share by verb and argument equality pattern.
Keep the original ground action and state for exact lookup and novelty.

Compare these conditions on identical queries.

* **Full** considers every fact using the existing agreement test.
* **Arguments** is the earlier supplied locality rule. It copies every
  relation with any object outside the call and ignores it for prerequisites.
* **Learned** sees the same full input as Full. Infer possible reads from
  successes, necessary reads from rejection evidence and writes from changes.
  Generalize persistence only from observed variation within a relation
  pattern. Report extrapolated facts separately from definite facts.
* **Inertia** is a control. When Full decides applicability, predict only
  witnessed changes, always copying everything else. It needs no learned
  persistence boundary. Count errors as well as coverage.

Report complete outcomes including exact post-states and correct rejections
over all 768 queries. Keep every abstention in the denominator. Separate
applicability, successful next states, wrong answers, novel ground inputs
and action bindings absent from the prefix. Distinguish the contribution
of estimates beyond agreement. Replay logs and predictions.

These domains favor the supplied argument rule. Separately test a controlled
case with a necessary fact and a change outside the arguments, a variable
distractor, a new predicate, an ambiguous correlate and a counterexample
to learned persistence. This diagnostic is illustrative. It does not
contribute to the Pyperplan scores. Commit the learner and scoring code
before running the reserved test.

## Rule audit

After freezing predictions, compare the 256-attempt shared learner with
the simulator declarations for each distinct grounded action in the held-out
queries. Report coverage, whether confirmed and possible reads bracket the
true prerequisites, exact add and delete sets, and how often a model
promoted to planning is exact. Count every distinct binding once. Several
bindings may share one schema. Include the counts for which no complete
success was seen. Check estimate witnesses in the original encoded states.

The earlier task 14 served as a development check. That audit caught a
spurious absence when an object became an argument and was represented by
a role. Regression tests cover this case before task 15 is run.

## Follow-up protocol for task 16

Task 15 found many cases where all successful examples shared incidental
facts. In Gripper, 88 of 90 bindings had the correct required inputs, but
only two had an exact upper bound. Reserve task 16 across all six domains.
Keep the same sampler, symbols, cutoffs, denominators, four conditions
and audit. Add a fifth forecast using a minimal conjunction when the
learned forecast abstains on applicability. Score all errors.

Use this estimate only on complete inputs after at least two different
complete successful input states. Require a nonempty set of individually
demonstrated prerequisites that explains every rejection. If the query
has all these inputs, temporarily suppose no more are necessary. Keep
the same restrictions for effects, argument variation and conflicts.
Do not promote these assumptions to planning. Report how often these
additional estimates were wrong or lacked a complete next state.
Commit before scoring. The earlier task 15 scores stay frozen.

## Results

One complete outcome means a correct rejection or a successful attempt with
an exact match on the entire next state. Each row contains 768 requests.
All abstentions and partial answers remain in the denominator. The context
size is per domain. See [the guide](action-scope.md) for the response fields.

| Task | Context | Full agreement | Supplied arguments | Learned persistence | Blind copying | Also use minimum reads |
|---|---:|---:|---:|---:|---:|---:|
| 15 | 0 | 0 | 0 | 0 | 0 | — |
| 15 | 16 | 143 | 304 | 143 | 334 | — |
| 15 | 64 | 271 | 581 | 365 | 492 | — |
| 15 | 256 | 489 | 729 | 679 | 680 | — |
| 16 | 0 | 0 | 0 | 0 | 0 | 0 |
| 16 | 16 | 174 | 370 | 188 | 379 | 198 |
| 16 | 64 | 329 | 626 | 410 | 461 | 519 |
| 16 | 256 | 496 | 734 | 655 | 656 | **715** |

The learned persistence rule gained 190 complete forecasts beyond agreement
on task 15 and 159 on task 16 at the longest prefix. Blind copying was one
case ahead on each. These simulators favor assuming that unobserved effects
never happen. The benefit of learning persistence here is an inspectable
reason to copy a fact or abstain. This experiment found no accuracy
advantage for persistence alone over the simpler baseline.

### Extra estimates and mistakes

At 256 observations on task 16, using the smallest explanation on top of
learned persistence produced 715 complete correct outcomes out of 768
(93.1%). Of those, 448 were exact next states out of 461 successes and
267 were correct rejections out of 307 failures. Exact lookup covered 79
requests. The combined forecast was exact on 636 of 689 previously unseen
action and state pairs and 343 of 374 requests for action bindings absent
from training. The 496 agreement-based answers remain separate in the API.

The extra estimates can misjudge applicability. No wrong complete outcome
was returned in these simulations. The conditional forecasts made the
following mistakes before a complete next state could be inferred.

| History | Extra applicability guesses | Wrong | Without full next state | Extra exact states |
|---:|---:|---:|---:|---:|
| 16 | 102 | 8 | 92 | 10 |
| 64 | 173 | 4 | 64 | 109 |
| 256 | 67 | 2 | 7 | 60 |

In Gripper task 16, events `e339` and `e383` asked for a drop in room B.
The robot held the correct ball in its right gripper. It was outside room B.
All prior observed rejections of that action could be explained by the
carrying requirement alone, so the minimum estimate omitted the room check.
The ordinary answer stayed unknown. Neither forecast supplied a complete
next state. The [controlled example](../tools/scope_demo.py) also shows
how a conditional forecast **can** supply a wrong complete state.

### Direct comparison with the simulator

The [audit](../tools/audit_scope.py) checks the raw log and every forecast
against the frozen prefix. It verifies persistence witnesses in the original
ground states, then opens the simulator declarations. These counts cover
distinct grounded operators among the 768 requests at the longest prefix.
Multiple operators can share one set of learned rules.

| Check | Task 15 | Task 16 |
|---|---:|---:|
| Distinct grounded actions | 577 | 584 |
| With a complete success for their shared schema | 566 | 568 |
| True prerequisites between required and possible sets | 566 | 568 |
| Required set exactly right | 495 | 450 |
| Possible set exactly right | 267 | 206 |
| Add and delete sets exactly right | 565 | 566 |
| Promoted to planning | 229 | 204 |
| Promoted with exact prerequisites and effects | 229 | 204 |

The two incomplete effect sets on task 16 missed changes. Neither had a
spurious change. A shared schema can forecast one situation while still
lacking evidence for use in a plan. Only 204 of 584 bindings on task 16
were covered by promoted rules. The walks contain correlated steps within
six previously studied domains. They measure single-step forecasts from
structured simulator observations. They do not establish autonomous
multi-step success or reliability on real tools.

### Reproduce

Use Python 3.12 with Pyperplan 2.1 and the [pinned archive](context-trial.md#reproduce).
Choose new directories. The task 15 code was frozen at `786749a` and
task 16 at `14bc467`. The follow-up adds a field to the model trace.
It leaves the four original task 15 forecasts unchanged.

```sh
export PYTHONHASHSEED=0
python3 -B tools/benchmark_scope.py data/scope15 --task 15
python3 -B tools/benchmark_scope.py data/scope16 --task 16
cmp data/scope15/scores.json benchmarks/scope/scores.json
cmp data/scope16/scores.json benchmarks/scope/task16.json
python3 -B tools/audit_scope.py data/scope15 | cmp - benchmarks/scope/audit.json
python3 -B tools/audit_scope.py data/scope16 | cmp - benchmarks/scope/task16-audit.json
python3 -BS tools/scope_demo.py | cmp - benchmarks/scope/demo.json
```
