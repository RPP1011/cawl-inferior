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
