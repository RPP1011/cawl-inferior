# Raw observation trial

Reserve all 225 SWE-bench development rows at Hugging Face revision
`e48e2bd1e9fecd5bbd641e9414ac59da9f2e69f6`. The manifest excludes every
previously used issue ID and base commit from Verified, Lite and original
test. The development repositories differ from the earlier test projects.
Use the issue and original Python files only during prediction. Compare
top 1, 3 and 5 file overlap with reference edits after prediction. Grade
all proposed patches where possible. Abstentions are unsolved.

Reserve the five Terminal-Bench 2.0 tasks in
[the file list](../benchmarks/raw/terminal-files.json) at revision
`f2e8c75e23add71613117eecc9498f53bcd7e04e`. None were in the six earlier
tasks. Selection used names, setup metadata and fixture sizes to choose
small file-oriented tasks with local verifiers. No instructions, solutions
or Python grader content were read to select them. Use original checks
in isolated containers. Disclose setup differences and incomplete grades.

Compare two conditions with the same CPU, data, workspace observations,
tool budget and existing repair and transformation rules. Enable automatic
entity and relation inference in one. Use new sessions per issue or task.
Freeze both paths before seeing fresh results. Report solved tasks apart
from partial checks, proposals, localization and trace coverage. Keep
every first attempt. Do not add issue-specific rules or read solutions.

## Recorded results

The [observation reader](raw-observations.md) changed what Cawl could
retrieve. It did not increase the number of completed tasks. The cohort
was committed at `fc647c2` before the experiments. The SWE-bench prediction
driver was fixed at `7a12901` and the two Harbor adapters at `7b2b05d`.
All results below count abstentions as failures.

| Measure | Discovery off | Discovery on |
|---|---:|---:|
| SWE-bench dev resolved | 2/225 | 2/225 |
| Nonempty patches | 5 | 5 |
| Patches touching a reference file | 3 | 3 |
| Reference file ranked first | 117 | 117 |
| Reference file in top 3 | 173 | 172 |
| Reference file in top 5 | 190 | 186 |
| Terminal-Bench tasks solved | 0/5 | 0/5 |
| Individual terminal checks passed | 0/14 | 0/14 |

### SWE-bench development split

The [225 rows](../benchmarks/raw/swe-dev.txt) use 215 distinct commits
across Astroid, Marshmallow, pydicom, pvlib, PyVista and SQLFluff. This
is the original development split, separate from the earlier test and
Verified runs. The input was the issue body and selected Python sources at
the base revision. The issue can contain a transcript. No dynamic probes,
new test output, reference patches or benchmark tests were given to the
repairer. One fresh session per condition and issue produced a patch or
abstention. File overlap was scored afterward against any reference path.

The ordered top five changed on 175 issues. There were 12 gains and 12
losses at rank one. With discovery, 182 of 186 issues with a top-five
hit still yielded no patch. The trace reported `no_supported_edit` on
179 of those and `ambiguous` on three. Both runs abstained on 220 issues
overall. All 225 serialized predictions were byte-identical between runs,
so each distinct proposal was graded once. A later full prediction replay
reproduced the ranks, evidence used to rank and patches. Three relation
counts changed after the addition of named-record extraction.

| Instance | Patch file rank off → on | Target tests passed | Regression tests passed | Resolved |
|---|---:|---:|---:|---|
| marshmallow-code__marshmallow-1343 | 1 → 2 | 1/1 | 24/24 | Yes |
| pylint-dev__astroid-1614 | 2 → 2 | 1/1 | 9/9 | Yes |
| pylint-dev__astroid-1866 | 2 → 2 | 0/1 | 10/10 | No |
| pydicom__pydicom-900 | 2 → 1 | 0/1 | 36/36 | No |
| sqlfluff__sqlfluff-3354 | 1 → 1 | 0/3 | 14/14 | No |

The existing `constraint_fallback` rule added `TypeError` to an exception
handler in Marshmallow and `KeyError` in Astroid. For both successes we
ran the same evaluation script on the unpatched image. Each original
failed its one target and passed every regression test. This supports
credit for the two patches under these checks. It does not establish
that catching a broader exception is correct for every input.

We used SWE-bench 4.1.0 in isolated Docker containers. For four cases we
streamed the published linux/amd64 image filesystems into containers
using the image environment and work directory. This saved disk space.
The SQLFluff image was inaccessible. That case used the pinned checkout
with Python 3.9.25, a local virtual environment, pytest 7.4.4 and the
unmodified harness script. All five reports were verified by rerunning
the grader over saved output and checking the patch and script bytes.
The rebuilt case failed. These are local measurements.

See the [grade and unpatched-control counts](../benchmarks/raw/swe-grades.json)
and [rank changes](../benchmarks/raw/localization.json).

### Which evidence helped?

- On pvlib-python-980, `pvlib.soiling.hsu` resolved to `pvlib/soiling.py#hsu`.
  The matching parameter `pm2_5` also contributed. The correct source moved
  ahead of `versioneer.py`. Neither run could propose a patch.
- On pvlib-python-1653, a pattern matching `zip(self.arrays, data)` in
  `pvlib/pvsystem.py` matched a common word in the issue. Its bonus of
  23.20 pushed that file from 76.52 to 99.71, above the correct `snow.py`
  at 96.66. Repetition alone was weak evidence of relevance.

A [post-hoc analysis](../benchmarks/raw/ablation.json) replayed the recorded
ranking features. Using only path, frame, symbol and signature evidence
gave 127 first-place hits and 191 top-five hits. Adding the inferred-pair
bonus gained one first-place hit and lost eleven. The bonus alone gave 109
first-place hits. These are retrieval diagnostics on the same issues. No
patches were generated in this analysis. A future trial could require
a link from the observed entity to the failing operation before awarding
a bonus, and test this on untouched data.

### Terminal-Bench 2.0

Both agents collected the same sorted paths and small text previews before
using the existing file workflow. The discovery agent turned those into a
graph and could use its fields to find an omitted input. Two read-only
commands count toward the 32-call budget. The survey visits `/app` and
`/data` to depth four, lists up to 32 visible files and reads complete
UTF-8 files up to 32 KiB each. The existing action host is confined to
`/app`. It cannot run arbitrary commands or load binary data from `/data`.

| Selected task | Files listed | Texts read | Relations | Checks passed in each run | Stopping point |
|---|---:|---:|---:|---:|---|
| constraints-scheduling | 3 | 3 | 27 | 0/3 | Output path |
| gcode-to-text | 1 | 0 | 2 | 0/2 | Unsupported transformation |
| merge-diff-arc-agi-task | 3 | 1 | 6 | 0/5 | Output path |
| multi-source-data-merger | 3 | 2 | 14 | 0/3 | Output path |
| regex-log | 0 | 0 | 0 | 0/1 | Output path |

The 49 relations include paths and extensions. Only the calendar task
produced recurring templates. The data merger also exposed column relations.
Four instructions failed the existing requirement to identify one explicit
output path. No task reached a successful write. After the trial we added
a guard against inferring a unique input from clipped observations.
Replaying the ten decisions with matching survey hashes reproduced every
decision. The [Harbor results](../benchmarks/raw/terminal.json) retain the
original first attempts. Both jobs completed with zero retries or errors.

These five tasks are a small file-oriented subset with adapted environments.
We used a local Python 3.13 slim Bookworm base and offline verifier packages,
preserving the prompts, fixture copies, Python checks and reward logic.
This replaced some Ubuntu and Python 3.11 images. The agent environment
omitted some original packages, including pandas and PyArrow in the merger.
The merger verifier still received its pinned versions. The two agents had
matching task and survey hashes. Do not extrapolate to the full leaderboard.

### Controlled examples

In a [generated input-swap test](../benchmarks/raw/controls.json), 16 pairs
placed a requested column in different files while leaving the instruction
unchanged. Discovery completed 32/32, up from 0/32. Both conditions declined
all 16 ambiguous requests. The reader also recovered the three pairs for
each of 32 generated operator names. These are narrow mechanism checks.

### Reproduction

Use an isolated machine with Docker. From the repository root, use a fresh
output directory for each new run. The data downloader fetches the pinned
development file and base revisions. The score and audit stages read the
reference paths after prediction.

```bash
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
python3 -m pip install pyarrow==27.0.0 swebench==4.1.0
python3 -B tools/raw_data.py --swe
python3 -B tools/raw_swe.py data/raw-swe
python3 -B tools/raw_swe.py data/raw-swe --score
python3 -B tools/raw_audit.py data/raw-swe
cmp data/raw-swe/baseline/predictions.jsonl data/raw-swe/discovery/predictions.jsonl
python3 -B tools/grade_source.py "$PWD/data/raw-swe/discovery"
python3 -B tools/raw_grades.py data/raw-swe
python3 -BS tools/raw_controls.py
python3 -BS tools/raw_demo.py
```

The grading command assumes access to published images. Use `--instance`
and `--namespace` on `grade_source.py` to run a locally built fallback.
The paired summary requires identical predictions and complete graded logs.
Supply `--controls DIR` to `raw_grades.py` to recheck unpatched runs with
`DIR/<instance_id>/{eval.sh,test_output.txt,report.json}`. To render the
recorded grades and localization alongside the original paired traces,
run `python3 -BS tools/raw_report.py data/raw-swe > traces.html`.

For the terminal run use a separate environment with Harbor 0.32.0 and
Docker Compose. The following stages the upstream checks with local wheels.

```bash
python3 -m pip install harbor==0.32.0
python3 -m pip download --dest data/grader-wheels --only-binary=:all: --python-version 3.13 \
  pytest==8.4.1 pytest-json-ctrf==0.3.5
python3 -m pip download --dest data/extra --only-binary=:all: --python-version 3.13 \
  --abi cp313 --platform manylinux_2_28_x86_64 --platform manylinux_2_27_x86_64 \
  --platform manylinux2014_x86_64 pandas==2.3.3 pyarrow==22.0.0
python3 -BS tools/raw_terminal_setup.py data/original-raw data/offline data/grader-wheels data/extra
export PYTHONPATH="$PWD"
for agent in Survey Discovery
do
  harbor run --path "$PWD/data/offline" -a "tools.terminal_agent:${agent}Agent" \
    --jobs-dir "$PWD/data/raw-jobs" --job-name "raw-$agent" --force-build -n 2
done
python3 -BS tools/raw_terminal_results.py data/raw-jobs
```
