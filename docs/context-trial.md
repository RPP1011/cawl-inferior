# Testing passive learning in context

## Protocol

Reserve Pyperplan task 13 in each of the same six domains. Use a fixed
seed per domain to generate logs independently of Cawl. Begin in the
official initial state and record 384 attempts. On even attempts sample a
uniformly random applicable grounded operator. On odd attempts sample from
all grounded operators. Restart from the initial state if no operator is
applicable. Rejections leave the world unchanged. The learner cannot request
a probe, set a fact, inspect the operator definitions or choose the workload.

Use the first 0, 16, 64 or 256 attempts as context. At every cutoff score
the **same final 128 attempts** with their observed before states, freezing
the training examples. Hide intervening and evaluation outcomes. Use opaque
ground operator and proposition IDs and independent per-operator sessions.
Compare with lookup by exact operator and before state. Report applicability
coverage, errors, complete outcomes including correct rejections, and exact
next states among applicable actions. Separate novel inputs from repeats
relative to each prefix. Retain every abstention in the overall denominator.

These are simulated chronological logs, not production traces. The sampling
policy deliberately includes both useful actions and rejected attempts.
Check the passive tool adapter, parameter transfer and temporary grammar
separately. Commit the predictor and driver before scoring the reserved tasks.
