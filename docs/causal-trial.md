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

## Results

Enabling the causal learner changed no submissions on either external
subset. The [Live grades](../benchmarks/causal/swe-grades.json) and
[Harbor results](../benchmarks/causal/terminal-grades.json) include all
reserved instances. A second, single-worker Live run reproduced the
predictions and traces of both arms byte for byte.

| Evaluation | Existing solver | With learned edits |
|---|---:|---:|
| SWE-bench Live Verified issues resolved | 0/185 | 0/185 |
| Terminal-Bench 2.0 tasks solved | 0/5 | 0/5 |
| Individual Terminal-Bench checks passed | 3/17 | 3/17 |
| Generated Python repairs passing held-out calls | 0/40 | 32/40 |

Both arms abstained on 179 issues and submitted the same six patches.
Every patch left at least one required test failing. The grades below
count required fixes separately from tests of preserved behavior. An
incomplete regression suite cannot establish success. A failure on a
required target still rules out a solution.

| Live issue | Required fixes passing | Regression tests passing | Evidence |
|---|---:|---:|---|
| pdm-3109 | 0/1 | 897/904 | Live |
| xarray-9498 | 0/1 | 6,322/6,322 | Live |
| xarray-9765 | 0/1 | Incomplete | Target rerun |
| xarray-9974 | 0/1 | 6,210/6,210 | Live |
| xarray-10141 | 0/2 | Incomplete | Target rerun |
| yt-dlp-12684 | 0/1 | 862/877 | Live |

The first five suites ran with a 15-minute command limit. The two
incomplete xarray suites reached it. The final grader uses the upstream
timeout, as did the yt-dlp run. For the two incomplete suites and two
other patches we also ran all the required target IDs with pytest on
fresh copies of the patched files in the same containers. All five
checks in those four independent runs reported `FAILED`. The checker
requires a failed test for this supplemental evidence. Setup errors alone
are insufficient. With networking disabled and no unpatched control
for these suites, we cannot attribute the seven pdm and fifteen yt-dlp
regression failures to the submitted changes.
These are local paired measurements on subsets, with no leaderboard claim.

The new search never reached a replayable assertion in a real issue.
For example, the existing rules applied the same change to the way
metadata is stored in four different xarray patches. In issue 10141,
both target tests still read floating-point data where they expected
unsigned integers. A lexical match gave no evidence linking the edit to
that failure. A useful next experiment would turn reported method calls,
intermediate variables and expected results into runnable examples, then
check candidate changes in isolation on another reserved set.


## What reached the learner

The manifests were committed at `c062984`. The paired repair and terminal
paths were fixed at `15ea4c4`, and the Live runner at `5ef37e7`. We kept
the first predictions. Later additions for teaching from outputs alone
and learning from a sandbox experiment are separate capabilities. The
external agents received neither user demonstrations nor previous tasks.
We added no names, input patterns or solutions specific to a benchmark
instance to the learner.

For [SWE-bench Live Verified](https://huggingface.co/datasets/SWE-bench-Live/SWE-bench-Live),
each session saw one report and the base revision's admissible Python
files, excluding tests. Both arms used [raw discovery](raw-observations.md)
on the same 20 files, searched the same top five with the existing repair
rules and could submit one diff. A pre-existing ambiguity was left unresolved.
Only the treatment could try [learned expression changes](causal-edits.md)
when the original search yielded no candidate.

| Stage | Issues |
|---|---:|
| Reserved and run | 185 |
| Submitted the same diff in both runs | 6 |
| Existing search returned an ambiguity | 1 |
| Entered the new search | 178 |
| At least one matching expression shape | 175 |
| At least one match in a named scope | 79 |
| A matched expression on a reported frame line | 0 |
| At least one replayable assertion | 0 |
| Additional patches | 0 |

A matching scope means that the enclosing function name appeared in the
report or a traceback pointed inside it. This is weak evidence. Of 253
linked expressions, 114 were indexing operations and 92 were length
calls. The [evidence audit](../benchmarks/causal/evidence.json) found
25 reports with conventional Python traceback frames. Only five of 185
reports contained a standalone Python assertion, only two of those used
a call, and none satisfied the input format. Assertions are not the only
way to express expected behavior. The reader misses prose, intermediate
variables, method calls, and interactions with library objects.

A correct reference file appeared first on 73 issues, within the first
three on 109, and within five on 128. The [file lists](../benchmarks/causal/localization.json)
were identical across arms. One submitted patch touched a reference file.
Five proposals used the existing missing-value rule and one used its
input-preservation rule. The [paired patch hashes](../benchmarks/causal/predictions.json)
cover every ID including abstentions. Only the runner labels differed.
No gold patch was used for generation.

## Terminal-Bench 2.0

We used the original instructions, fixtures, Python checks and reward
logic in [five matched Harbor trials per arm](../benchmarks/causal/terminal-grades.json).
Both jobs completed without errors or retries. Both agents inspected
the same paths and files and shared the 32-command budget. After two
survey commands and the existing file workflow, both could attempt
source repair on eligible Python files under `/app`. We verified paired
task and observation hashes.

| Task | Python sources | Matching expressions | Checks passed, each arm | Workflow stopping point |
|---|---:|---:|---:|---|
| largest-eigenval | 2 | 2 | 2/3 | Output path |
| llm-inference-batching-scheduler | 3 | 20 | 1/6 | Output path |
| modernize-scientific-stack | 1 | 0 | 0/2 | Output path |
| raman-fitting | 0 | 0 | 0/3 | Unsupported transformation |
| sparql-university | 0 | 0 | 0/3 | Unsupported output format |

No run wrote or changed a file. Three checks already passed in the
starting state, two on the existing eigenvalue implementation and one on
input integrity. The first three tasks reached the source path after
the ordinary workflow could not bind a single output. No eligible
intervention had a testable goal. The other two provided no usable
Python source to edit. Overall both agents solved 0/5 and passed 3/17
individual checks. This is a small local subset, with a restricted
file agent.

The offline environments used Python 3.13 slim Bookworm. This replaced
Ubuntu on the graph task. The scientific stack retained the specified
Python packages but omitted the system toolchain installation. Pinned
verifier wheels were installed locally in place of the network bootstrap.
These adaptations and the restricted adapter limit comparability with
standard leaderboard runs.

## Independent controls

The [generated exercises](../benchmarks/causal/controls.json) test the
mechanism under favorable conditions. Each of ten expression patterns
was repeated with four sets of names and inputs. Two explicit assertions
per function supplied one failure and one preserved result. After prediction,
an isolated Python process checked all five calls, including three reserved
inputs. The baseline repaired 0/40. The default set of eight interventions
repaired 32/40. Two more demonstrated patterns brought the result to 40/40.
All three arms declined every case missing its control and every case with
a contradictory assertion. These are constructed checks of the taught patterns.

A [separate end-to-end fixture](../benchmarks/causal/terminal-control.json)
ran the same two terminal adapters on a small division function. Only the
intervention arm changed the file and passed two held-out calls. This
fixture is excluded from Terminal-Bench.

## Reproduce

Check out `75a1685` to reproduce this historical trial. The newer
[evidence checks](checked-repair.md) change the causal solver's decisions.

Use Linux with Docker and separate Python environments for the Live and
Harbor tools. Run from the repository root. The data tools use pinned
manifests. The Live scoring stages use reference data only after prediction.
Use a fresh output directory for a new comparison.

```sh
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
python3 -m pip install pyarrow==27.0.0 swebench==4.1.0
python3 -B tools/causal_data.py --swe
python3 -B tools/causal_swe.py data/paired
python3 -B tools/causal_swe.py data/paired --score
python3 -B tools/causal_audit.py data/paired
git clone https://github.com/microsoft/SWE-bench-Live data/live-evaluator
git -C data/live-evaluator checkout c162b30735aeac2c87add60a0f03a6885eaa3604
git -C data/live-evaluator submodule update --init launch
python3 -c 'import json,sys; print(*json.load(sys.stdin)["submitted"],sep="\n")' < benchmarks/causal/predictions.json |
while read -r key
do
  python3 -B tools/causal_grade.py data/paired data/live-evaluator "$key"
done
python3 -B tools/causal_results.py data/paired data/live-evaluator
python3 -BS tools/causal_report.py data/paired > traces.html
```

The archived results checker requires the frozen prediction digests. It
checks both arms and reruns the Live parser and resolution function on each
saved test log. The six predictions were identical between arms, so each
issue and patch pair needed only one grade. The normal grading command
pulls the published images. On a space-limited Docker VFS machine this
run instead used `--crane /path/to/crane` with an empty scratch image
tagged `cawl-eval-empty:pilot`. It streamed each digest-pinned filesystem
with its environment into a fresh container and used RepoLaunch's Linux
runtime. Networking was disabled.

```sh
python3 -m pip install harbor==0.32.0
python3 -B tools/causal_data.py --terminal data/terminal
export PYTHONPATH="$PWD"
for arm in Matched Intervention
do
  harbor run --path "$PWD/data/terminal/offline" -a "tools.causal_agent:${arm}Agent" \
    --jobs-dir "$PWD/data/terminal/jobs" --job-name "causal-$arm" --force-build -n 2
done
python3 -BS tools/causal_terminal_results.py data/terminal/jobs
python3 -B tools/causal_terminal_control.py
python3 -BS tools/causal_controls.py
python3 -BS tools/causal_example.py
```
