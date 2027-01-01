# World program evaluation

## SWE-bench Verified baseline

For the follow-up with Python source facts and repair rules, see the [graded patches and trace examples](source-traces.md).

**No verified issues resolved.** We used the [500-instance test set](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/tree/c104f840cc67f8b6eec6f759ebc8b2693d585d4a) and ran the official SWE-bench 4.1.0 harness locally. All predictions were empty patches. The harness skipped them, so no repository tests ran. These two runs overlap. They should never be added together or presented as a full repository-enabled leaderboard evaluation.

| Mode | Problems | Nonempty patches | Test runs | Resolved |
|---|---:|---:|---:|---:|
| Issue text only | 500 | 0 | 0 | 0 |
| Base repository available | 12 | 0 | 0 | 0 |

**Issue text only.** The [runner](../tools/benchmark_swe.py) asks a fresh Cawl chat session for a unified diff per issue. The parser accepts a complete diff with standard headers and a hunk. Three prompts exceeded the context limit. All three remain in the denominator. This measures the existing chat interface's ability to return a patch with no checkout.

**Base repository available.** We selected the first row in dataset order for each of the 12 repositories before inspecting the prompts. Each source archive came from its specified base commit. The [Python adapter](../src/repository.py) considers regular UTF-8 Python files up to 2 MB, skipping hidden paths and common test paths. The host never imports the checkout. The adapter ranks candidates by path mentions, shared identifiers, definition matches and term rarity. The world stores up to 20 rows in `sources` and selects the highest score. The edit rule requires a unique leading file and an explicit, unambiguous identifier substitution. All 12 stopped at the edit step. The separate [authored control](../tests/test_repository.py) applied a typo fix with Git.

After prediction we used the files touched by the reference patch only for [localization scoring](../tools/score_swe.py). At least one such file was first on **8/12** issues and within the first three on **10/12**. The top five matched on the same 10 issues. This metric can credit one match on a multi-file task. It says nothing about whether the right line or behavior was identified. The cohort is small, repository-balanced and deterministic.

The runner reads only instance IDs, repository names, base commits and problem statements from the pinned Parquet file. The model receives no solution patches, test patches, hints or pass/fail labels. The grader reads those records after predictions are complete. Use a fresh output directory each time. Keep the grading environment separate from any future agent workspace. The official harness requires Docker, and nonempty patches may cause large image downloads and test execution. Use an isolated environment without sensitive mounts.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install swebench==4.1.0
.venv/bin/python tools/benchmark_swe.py data/issue-only --download
.venv/bin/python tools/benchmark_swe.py data/repositories --download --repositories
.venv/bin/python tools/score_swe.py data/issue-only
.venv/bin/python tools/score_swe.py data/repositories
```

## Cross-modal program transfer

The [control](../tools/world_transfer.py) learned a program in two small authored worlds. We supplied one possible spatial predicate and one candidate numeric field. The first observation admitted four candidates. The second left one, sum the weights of items left of the port. We transferred that program to fresh sessions with unfamiliar object names, using 500 previously studied SpatialEval maps, a short story about two holders and a simulated inventory tool. The original reference direction determines whether the depot lies west of the port. It enters only during grading.

Each image has two assignments of the printed labels to the depot and port, crossed with two weight assignments. Expected values are 3 and 8 when the parcel is west of the port, and 0 in the other two conditions. A complete group requires all four answers. We got **479/500 complete groups**, **1,916/2,000 correct**, 84 abstentions and zero wrong numeric answers. Removing the image, the story or the tool data separately produced zero answers in each set of 500 controls.

These are derived questions using the [existing OCR pipeline](world-evaluation.md). The repeated variants are correlated. The earlier two-way role test also scored 479/500. This experiment measures composition across sources under a supplied grammar. It does not establish better vision or open-ended programming.

```sh
python3 -BS tools/world_transfer.py
# For the image evaluation, follow the optional vision setup in world-evaluation.md.
.venv/bin/python tools/benchmark_spatialeval.py --download --cache data/ocr --outcomes data/spatial.jsonl
.venv/bin/python tools/world_transfer.py --maps --cache data/ocr
```

## Other checks

* [Terminal-Bench](terminal.md) stayed at 1/3 on the exposed pilot and 0/3 on the second, now exposed set. All 20 checks ran. The log job read 164 files, matched 89,553 events and passed both checks in 12.71 seconds of agent wall time. Its report now uses the same filter and sum operations as world queries.
* All 3,000 original SpatialEval predictions matched the previous local run. Spatial-Map scored 1,185/1,500 and Maze-Nav scored 1,500/1,500.
* All 840 single-call BFCL predictions matched the earlier run. The SCAN table sample remained 128/128. The frozen core checksums were unchanged.

See the [machine-readable results](../benchmarks/coherent-results.json) and [working examples](world-programs.md).
