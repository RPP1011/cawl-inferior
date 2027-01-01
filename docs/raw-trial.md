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
