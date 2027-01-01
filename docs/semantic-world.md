# Testing shared Python facts on fresh repairs

**Cawl resolved zero fresh issues.** We tested each of the 11 nonempty predictions with the SWE-bench harness. The other 663 cases are abstentions. The new solver proposed edits in cases where the previous solver always abstained. Both scored zero. We kept the unsuccessful results and made no edits to the solver based on them.

| Group | Tasks | No supported edit | Ambiguous | Patches tested | Resolved |
|---|---:|---:|---:|---:|---:|
| Verified outside the prior 26 | 474 | 464 | 2 | 8 | 0 |
| Lite without Verified overlap | 200 | 193 | 4 | 3 | 0 |

The [results file](../benchmarks/fresh-results.json) contains the per-patch test counts, issue cue controls, upstream image digests and test-log hashes. These are local subset runs. The [previous development cases](source-traces.md) are excluded.

## What the world can now represent

In addition to [syntax and line references](source-traces.md), the Python observer records four more tables. These use the existing world query operators. You can ask follow-up questions in a session that also has a scene, a story, tool results or [Wikipedia facts](wiki-facts.md).

| Table | What a row represents | Limits |
|---|---|---|
| `identities` | A name bound to a token for a parameter, assignment, allocation or copy | Tokens describe one static scope in one file. Dynamic Python can create aliases the model misses. |
| `flows` | An assignment, mutation, positional or keyword argument, or return, with its source token when known | It tracks straight-line statements and simple branches. It can lose bindings at loops and complex control flow. |
| `inheritance` | A local parent, ancestor distance, or nearest overridden method | It stops at ambiguity, cycles, external classes or multiple inheritance. |
| `constraints` | A possible requirement, the observed expression and the proposed alternative, with a source span | These are hypotheses. The code's actual contract may be different. |

Run `python3 -BS src/solve.py`. This authored example has two possible problems. Sorting can mutate the caller's list, and the child method drops a limit that its parent accepts.

```jsonl
{"world":{"source":{"path":"example.py","focus":"Client.pack","text":"class Service:\n    def pack(self, rows, limit=None):\n        return rows[:limit]\nclass Client(Service):\n    def pack(self, rows, limit=None):\n        items = rows\n        items.sort()\n        return super().pack(items)\n"}}}
{"text":"Select name in identities where identity = Client.pack@5.19"}
{"text":"Select source in flows where kind = mutate"}
{"text":"Select ancestor in inheritance"}
{"text":"Select subject in constraints where kind = forward"}
{"repair":{"issue":"Client.pack ignores limit","files":{"example.py":"class Service:\n    def pack(self, rows, limit=None):\n        return rows[:limit]\nclass Client(Service):\n    def pack(self, rows, limit=None):\n        items = rows\n        items.sort()\n        return super().pack(items)\n"}}}
```

The four queries return `["rows", "items"]`, `["items"]`, `["Service"]` and `["limit"]`. The input on line 5, UTF-8 column 19, and the name assigned on line 6 share an identity. The issue supplies evidence for forwarding the limit. Cawl proposes a single change.

```diff
-        return super().pack(items)
+        return super().pack(items, limit=limit)
```

The [flow analyzer](../src/source_semantics.py) and [constraint generator](../src/source_constraints.py) use Python syntax. The [repair search](../src/source_behavior.py) combines issue wording and traceback locations with those world facts. It checks whether re-parsing removes the particular concern or broadens an exception handler to the reported type. It accepts only one distinct patch across the rules. Rechecking its own hypothesis can confirm a change to the syntax even when the hypothesis is wrong. Prediction never imports the project or runs its tests.

## How we kept the new cases separate

* **Verified.** The [original 26 source cases](source-traces.md) were excluded. The other 474 issues had been processed by an earlier issue-only baseline. This is their first repository repair experiment. The [manifest](../tools/fresh_swe.py) was committed at `a41ecf3` before implementing the new inference code.
* **Lite.** After freezing the solver we took the entire [300-case test split](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite/tree/6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2). We removed 93 overlapping issue IDs and another seven tasks sharing a Verified base revision. The remaining 200 have both new IDs and new revisions. They come from familiar projects.
* The comparison used the previous solver at `a41ecf3` and the new solver at `df9ec4a`, in separate exported trees with the same [prediction driver](../tools/fresh_predict.py). For Lite the driver at `4801b97` added split selection to both trees. The two versions received identical snapshots, issue text and file rankings on every row. We supplied no IDs, grader data, test patches or reference solutions to Cawl. The new rules were built against authored examples, without adding predicates for particular benchmark issues, paths or project APIs.
* The old solver proposed zero patches in either group. The new solver proposed eight on Verified and three on Lite. Six other cases produced multiple distinct edits, causing abstention. The remaining 657 produced no supported edit. None of the 11 submitted edits used a suggested patch from the issue.
* We graded the frozen predictions locally with SWE-bench 4.1.0 in Docker on x86-64 Linux. Empty predictions were skipped. We compare each stored grader diff with the original prediction bytes. We did not change or resubmit predictions in response to failures.

### Did it find relevant files?

After prediction, a [separate scorer](../tools/fresh_localization.py) compared file paths with those changed by the reference patch. Both systems ranked exactly the same files. A hit here only requires one overlapping file. It may miss other needed files or identify the wrong function.

| Group | Top 1 | Top 3 | Top 5 | Submitted patch touched a reference file |
|---|---:|---:|---:|---:|
| Verified | 241/474 | 343/474 | 389/474 | 5/8 |
| Lite | 99/200 | 135/200 | 149/200 | 0/3 |

On 538 of 674 issues, the shortlist contained at least one relevant file. Only five of the eleven proposed patches selected such a file. Even selecting the right file leaves the harder task of identifying which operation is responsible for the failure.

## Why more proposals can still fail

Nine proposals changed a truth test to distinguish a missing argument from a false value. One tried a comparison protocol guard. One extended an exception handler. The rules for isolating inputs and forwarding dropped arguments worked on authored examples but yielded no unique submission in this experiment.

* **Django 13658.** Cawl proposed `argv if argv is not None else sys.argv[:]`. That distinguishes an empty list from a missing argument. The issue concerned a computed program name that did not reach the command parser. The proposed edit left the missing data flow intact. The target test failed and 181 regression tests passed.
* **SymPy 14711.** The proposed guard returned `NotImplemented` for non-vectors before the method's special handling for zero. The original failure remained and one regression test failed. A general comparison rule can conflict with a deliberate coercion in the method.
* **xarray 6599.** The issue concerned evaluating a polynomial with time coordinates. A zero in the report triggered the presence rule for `Dataset.copy`. The patch replaced `if data:` with `if data is not None:`, sending empty mappings through a completeness check. The target test and 226 of 264 benchmark-designated regression tests failed. The repeated exception said that the data must contain all variables. The 38 remaining regression checks passed.
* **Controls.** The [paired audit](../tools/audit_fresh.py) recovered all 11 patches from the selected file alone. Removing the issue details or supplying the patched file produced 11 abstentions in each condition. Masking every whole-token occurrence of each recorded cue changed or suppressed eight proposals. This operation can also change literals and traceback text. It measures sensitivity to a cue. It cannot establish that the cue describes the right object.

The most useful next test would require an explicit failing example or a trace linking the reported input to the specific expression being changed. For example, before changing the default for `argv`, show a failing case where the path taken by an empty list causes the observed behavior. Check neighboring values against the original function as well.

The report counts benchmark-designated target and regression checks. We did not independently rerun the unpatched repositories to attribute each failing check to a particular edit. A passing subset of a large target group does not establish that the patch fixed those tests. For example, Django 13321 still missed 18 target checks, and pytest 7168 encountered an internal error before completing its target group.

## Reproduce the experiment

Use the pinned [Verified](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/tree/c104f840cc67f8b6eec6f759ebc8b2693d585d4a) and Lite downloads. A complete set of source archives needs about 6 GB. Grading requires isolated Docker with substantially more space. The standard command pulls the published test images directly. Log into no services inside the grading environment and avoid mounting sensitive directories.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install swebench==4.1.0 pyarrow==27.0.0
.venv/bin/python tools/fresh_swe.py --download
.venv/bin/python tools/fresh_swe.py --lite --download
.venv/bin/python tools/fresh_predict.py data/verified-fresh
.venv/bin/python tools/fresh_predict.py data/lite-fresh --lite
.venv/bin/python tools/fresh_localization.py data/verified-fresh data/lite-fresh
.venv/bin/python tools/grade_source.py data/verified-fresh
.venv/bin/python tools/grade_source.py data/lite-fresh
.venv/bin/python tools/source_report.py data/verified-fresh data/verified-traces.html
.venv/bin/python tools/source_report.py data/lite-fresh data/lite-traces.html
```

For the paired run, export `a41ecf3` and `df9ec4a` into separate trees, use the same two current driver files `tools/fresh_swe.py` and `tools/fresh_predict.py` in both, and make the downloaded `data` directory available to each. Run each predictor with fresh output paths. Compare each pair with `tools/audit_fresh.py BASELINE CANDIDATE` from the current tree. Use `--summary-only` on the grader to recompute aggregates from saved harness reports.

### Local grading environment

The 32 GB workspace used Docker's VFS driver, which copies the filesystem for each layer. To fit the published instance images, we used `crane export` by Linux AMD64 digest. Two Django runs used flattened imports. For the other submissions, the harness container builder populated an empty stopped Docker container from the exported filesystem, using the published working directory and environment with networking disabled. The harness still handled applying predictions, running the repository evaluation scripts and grading the logs. This is a local experiment with a custom image loading step.

The rootless Docker user namespace required remapping 338 high-numbered owner IDs in the Matplotlib archive. Some xarray exports had dangling hard links in the Conda package cache. We deferred links until their targets existed and omitted unresolved links only under `/opt/miniconda3/pkgs/`. The loader aborts if links elsewhere cannot be resolved. Neither the source files nor the generated evaluation scripts were edited for these retries.

Two Django processes reported a cleanup error when Docker tried to list another container that had already exited. Both had already written their test logs and per-case reports. To check the results independently of that cleanup step, `tools/recheck_grades.py DIRECTORY` verifies the original diff, regenerates the evaluation script from the pinned instance, compares the saved script, and re-runs the SWE-bench grading function on the raw log. An incomplete or inconsistent report fails this check.

All 11 saved reports matched the regraded logs and all applied patch bytes matched the frozen predictions. The three xarray runs each omitted 397 dangling cache entries. The upstream image digests and the import method for each submission are recorded alongside the results.
