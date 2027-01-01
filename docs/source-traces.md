# How Cawl got from a bug report to a patch

Cawl records which files it ranked, which Python facts it selected, which rule produced a patch and where each edit goes. A separate SWE-bench run checks the patch. The traces below use line numbers from each issue's base commit.

| Selected SWE-bench Verified cases | Issues | Patches tested | Resolved |
| --- | ---: | ---: | ---: |
| Development cases used to design rules | 12 | 4 | 4 |
| Additional issues without diff-like lines | 9 | 0 | 0 |
| Additional issues with diff-like lines | 5 | 1 | 1 |

The main limitation is transfer. Four rules fixed bugs that informed their design. The only additional success used a replacement supplied in the issue. See the [per-case results and controls](../benchmarks/source-results.json).

## Pytest · keep the same list

In [pytest-10051](https://github.com/pytest-dev/pytest/blob/aa55975c7d3f6c9f6d7f68accc41bb7cadf0eb9a/src/_pytest/logging.py#L343-L348), the issue says “same list” and names `clear` and `records`. Cawl ranked `src/_pytest/logging.py` first. Two world queries matched.

| Collection | Filters | Rows read | Matching line |
| --- | --- | ---: | --- |
| `calls` | `scope = LogCaptureFixture.clear` and `callee = self.handler.reset` | 1 | [443](https://github.com/pytest-dev/pytest/blob/aa55975c7d3f6c9f6d7f68accc41bb7cadf0eb9a/src/_pytest/logging.py#L443) |
| `assignments` | `scope = LogCaptureHandler.reset` and `target = self.records` and `value = []` | 2 | [345](https://github.com/pytest-dev/pytest/blob/aa55975c7d3f6c9f6d7f68accc41bb7cadf0eb9a/src/_pytest/logging.py#L345) |

Replacing a list leaves anyone holding the old list looking at stale contents. The `preserve_alias` rule keeps `reset` available for fresh initialization, adds a method that empties the existing list and changes the fixture's call.

```diff
     def reset(self) -> None:
         self.records = []
         self.stream = StringIO()

+    def clear(self) -> None:
+        self.records.clear()
+        self.stream = StringIO()
```

```diff
-        self.handler.reset()
+        self.handler.clear()
```

Cawl matched the two methods by name and structure in one file. It did not establish the runtime type of `self.handler`. The grader confirmed the behavior on one previously failing test and 15 regression tests.

## Astropy · find the asymmetric assignment

For [astropy-12907](https://github.com/astropy/astropy/blob/d16bfe05a744909de4b27f5875fe0d4ed41ce607/astropy/modeling/separable.py#L219-L247), the word `nested` enabled the `mirror_operand` rule. Cawl ranked `separable.py` second among 496 available files. The syntax tree showed two adjacent branches with matching type checks and array allocation calls. One branch copied `left` on line 240. The other used a constant.

The world query selected `left` and `right` from the parameters of `_cstack` on line 219. The next query read seven assignments. Here is the matching part of the recorded trace.

```json
{
  "plan": {
    "from": "assignments", "op": "select", "field": "line",
    "where": [["scope", "=", "_cstack"], ["expression", "=", "Constant"]]
  },
  "status": "computed",
  "scanned": 7,
  "matches": [{"at": "/source/astropy/modeling/separable.py#L245:8", "value": 245}]
}
```

```diff
-        cright[-right.shape[0]:, -right.shape[1]:] = 1
+        cright[-right.shape[0]:, -right.shape[1]:] = right
```

This is a symmetry heuristic. Some pairs of branches are intentionally different. The grader confirmed both failing tests were fixed and 13 regression tests stayed green.

## Three other patches

* **[Flask-5014](https://github.com/pallets/flask/blob/7ee9ceb71e868944a46e1ff00b506772a53a4f1d/src/flask/blueprints.py#L172-L202)**. The third file, `blueprints.py`, contained `Blueprint.__init__`. Cawl matched “non-empty name” to the parameter on line 174. Two of 30 references used `name`. The two existing conditions checked periods in the name and a missing URL default. The `nonempty_argument` rule inserted `if not name:` and a `ValueError` before line 185. One failing test was fixed and 59 regressions passed.
* **[scikit-learn-10297](https://github.com/scikit-learn/scikit-learn/blob/b90661d6a46aa3619d3eec94d5281f5888add501/sklearn/linear_model/ridge.py#L1335-L1339)**. `RidgeClassifierCV.__init__` lacked the reported keyword. The parent [_BaseRidgeCV constructor](https://github.com/scikit-learn/scikit-learn/blob/b90661d6a46aa3619d3eec94d5281f5888add501/sklearn/linear_model/ridge.py#L1091) already accepted `store_cv_values=False`. The `forward_keyword` rule copied the default into the child signature and passed `store_cv_values=store_cv_values` to the parent call. One failing test was fixed and 28 regressions passed.
* **[Django-16255](https://github.com/django/django/blob/444b6da7cc229a58a2c476a52e45233001dc7073/django/contrib/sitemaps/__init__.py#L171)**. The issue supplied the before and after lines. Cawl found one occurrence of `except TypeError:` inside `Sitemap.get_latest_lastmod`, matched a reference on line 171 and proposed `except (TypeError, ValueError):`. The `issue_suggestion` rule checks the syntax and compares a limited set of operations before and after. One failing test was fixed and 36 regressions passed. Count this as applying a supplied suggestion. Treat any generated diff as untrusted.

## An abstention

[Astropy-14182](https://github.com/astropy/astropy/blob/a5917978be39d13cd90b517e1de4e7a539ffaa48/astropy/io/ascii/core.py) requested support for header rows in reStructuredText output. The explicit path `astropy/io/ascii/core.py` ranked first. Each of the six rules ran on five files with zero proposals and zero recorded errors. Cawl returned `no_supported_edit` with zero candidates. No grader ran. The log does not identify every rejected syntax node or prove that file ranking was correct.

## Inspect a case locally

Run `python3 -BS src/solve.py` from the repository root and send one JSON object per line.

```jsonl
{"world":{"source":{"path":"demo.py","text":"class Tag:\n    def __init__(self, label):\n        self.label = label\n"},"question":"Select name in parameters where scope = Tag.__init__"}}
{"repair":{"issue":"Tag should raise ValueError on an empty label.","files":{"demo.py":"class Tag:\n    def __init__(self, label):\n        self.label = label\n"}}}
{"world":{"collection":"repairs"}}
```

The first answer is `["self", "label"]`. The second contains the patch and trace. The last exposes the proposed insertion before line 3. Cawl leaves the file unchanged.

[Source ingestion](../src/source_world.py) parses Python into `symbols`, `parameters`, `bases`, `assignments`, `references`, `calls` and `conditions`. These tables use the same [query engine](world-programs.md) as scenes, narratives and tool observations. For a large module, set `focus` to a qualified name such as `Tag.__init__`. During repair, the [rules](../src/source_repair.py) also inspect the syntax tree directly. They stage focused tables, query specific facts and accept exactly one distinct diff. They compile the proposed source without importing or executing it. The chosen focus remains in the session alongside `sources` and `repairs`. Evidence from other scopes stays in the trace.

* `ranking` shows the top five files and leading terms. `rules` counts files examined, proposals and errors. `skipped` lists files that could not be parsed.
* `queries` records the selected candidate's world queries. `matches` lists filtered rows. `evidence` includes every row read by those queries, including rows filtered out. `bindings` records values used by the rule.
* `changes` records proposed edits in descending byte order. Lines start at one, UTF-8 columns and offsets start at zero, and the end offset is exclusive. Text previews are capped at 240 characters. The complete diff is in `predictions.jsonl`.

## How the experiment ran

The [baseline](coherent-evaluation.md) proposed zero edits on the first issue from each of the 12 repositories. We used those cases for development. Before adding the source rules we pinned a [selection script](../tools/source_trials.py) that also looks for keyword errors, empty values, aliasing, defaults and diff-like lines in the other issue descriptions. This produced 14 additional cases. All 500 descriptions had been processed in the earlier issue-only experiment. This selection is small and nonrandom. It cannot estimate performance on the full benchmark.

Prediction used the issue and regular UTF-8 Python files from the base commit, excluding common test paths and files over 2 MB. The model received no reference patches, new tests, hints or grader labels. The [grader](../tools/grade_source.py) ran only on nonempty patches. It checks the prediction against the saved harness diff. The trace replay reproduced every original prediction byte for byte, including 21 abstentions.

For each of the four proposed development patches, the [controls](../tools/source_controls.py) isolated the selected file, renamed its path and enclosing symbol, and updated mentions in the issue. All four patched files matched the corresponding renamed outputs. Replacing the issue with a generic request or supplying the patched file produced zero edits in each condition. These checks use Git to apply the patch. They do not exercise file ranking or run the projects' tests on the renamed variants.

The local run used the official SWE-bench 4.1.0 harness and Docker on Linux x86-64. Flask ran on the original published image. The other four images were flattened using `crane export` and `docker import` to fit a 32 GB disk with Docker's VFS driver. We kept the environment, command and working directory. The [results](../benchmarks/source-results.json) record the upstream digests. Two container creation timeouts required retries with a 300-second Docker client timeout. Predictions stayed fixed.

### Reproduce

Use a fresh output directory. The commands below use the published images directly and require substantial disk space. Run the grading step in an isolated Docker environment without sensitive mounts. Only the grading step executes project code.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install swebench==4.1.0 pyarrow==27.0.0
.venv/bin/python tools/source_trials.py --download --predict data/run-source
.venv/bin/python tools/source_controls.py data/run-source > data/run-source/controls.json
.venv/bin/python tools/grade_source.py data/run-source
.venv/bin/python tools/source_report.py data/run-source data/run-source/traces.html
```

To try one group, add `--split development`, `--split transfer` or `--split diff` to the prediction command. Use `--summary-only` on the grader to rebuild counts from existing logs. The [HTML report](../tools/source_report.py) runs offline and shows both proposals and abstentions.
