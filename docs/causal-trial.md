# Trial protocol for learned causal edits

Reserve [185 Live Verified issues](../benchmarks/causal/live.txt) at
`SWE-bench-Live/SWE-bench-Live` revision `dab87cb04e8200db52ed385e6cb91af853a29595`.
All rows from 20 Python projects chosen by repository metadata for local
source and test feasibility are included. The 177 base revisions and 185
IDs have no overlap with our previous Verified, Lite, original test and
development sets. Measure patch proposals, overlap with reference files
after prediction and independently graded resolutions. Keep abstentions
and missing data in the denominator. Only the issue and the base Python
files are available to the predictor.

Reserve [five Terminal-Bench 2.0 tasks](../benchmarks/causal/terminal.json)
at `harborframework/terminal-bench-2.0` revision
`f2e8c75e23add71613117eecc9498f53bcd7e04e`. These tasks have local data or
source fixtures. Selection used names, file metadata and Dockerfiles.
All are disjoint from the 11 previous tasks. Keep original prompts, files
and verifier tests. Record environment adaptations and check-level results.

Freeze inference before reading the new reports, instructions, fixture
contents or verifier tests. Both arms get the existing discovery features
and repair rules, identical inputs and action budgets, and fresh sessions.
The treatment can apply learned edits after the current solver abstains.
No benchmark solutions, test examples or successful fixes may teach the
model. Use independent controlled interventions and log both changes and
preserved behavior. Record abstentions and distinguish missing evidence,
failed checks, and ungraded patches. Retain first attempts. No retuning
against the results.
