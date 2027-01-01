# Executable observations in the shared world

Cawl can propose small Python changes, show the first counterexample for each rejected
edit and expose the records to the existing world query language. On the [first
external trial](execution-trial.md) two of 31 functions passed every visible and
held-out case after repair. The report reader found no runnable SWE-bench tasks.

## Try a case

Use Python 3.11 or later with a local Linux Docker engine. Fetch the pinned image once.

```sh
docker pull python@sha256:e7eb637a371cde6969075753238611dfda78dc9eeea4b5790708ebf4f1addee7
python3 -BS src/solve.py
```

Paste one JSON object per line. Keep the same process for follow-up questions.

```jsonl
{"experiment":{"source":{"path":"demo.py","focus":"process","text":"def process(items, limit=None):\n    items.sort()\n    return items\n"},"issue":"Limit the number of results. Preserve the original list. Return a copy.","cases":[{"args":[[3,1,2],1],"expect":[1]},{"args":[[4,3,2],2],"expect":[2,3]},{"args":[[2,1],0],"expect":[]},{"args":[[3,2]],"expect":[2,3]}],"learn":true}}
{"text":"Select rule in branches where status = selected"}
{"text":"Select value in executions where op = mutate"}
{"text":"Select identity in executions where branch = 0 and case = 0 and op = mutate"}
{"world":{"collection":"checks"}}
{"world":{"collection":"patterns"}}
```

The initial sort mutates object 1, whose parameter binding is `process@1.12`.
The original returns that object. A prefix slice gives the expected value but
the mutation still violates `unchanged(items)`. Copying before the sort prevents
that mutation. Cawl proposes this diff after testing 11 alternatives.

```diff
 def process(items, limit=None):
+    items = items.copy()
     items.sort()
-    return items
+    return items[:limit]
```

Run `python3 -BS tools/execution_demo.py` for four raw traces. The first trial asks
only for a limit, so a slice is sufficient. The second adds input preservation and
a distinct return object, and records schema outcomes. The third uses new identifier
names. The fourth asks for a different slice through its examples.

## What Cawl sees

The optional `issue` accepts short sentences separated by periods or newlines.
The examples define expected return values. Unknown phrases and ambiguous bindings
are errors. Name a parameter explicitly when several could match.

| Sentence | Predicate tested on each successful call |
|---|---|
| Limit the number of results by limit | Output is a string or list. Its length is at most the nonnegative integer bound. None leaves the length unrestricted. |
| Preserve items unchanged | The final value of the argument equals its original value. A temporary mutation that gets undone can pass. |
| Return a copy of items | The return has the same list or dictionary type and a distinct top-level identity. The examples check the content. |
| Preserve relative order of items | Output is a subsequence of the input, respecting duplicates. |
| Never return null | Output is different from None. |

The experiment requires a single top-level function, its small Python module and
2–16 distinct JSON calls with `args`, optional `kwargs` and `expect`. Use portable
JSON data. Tuples and iterators in the output become arrays, numeric equality is
exact and booleans stay distinct from numbers. There is no oracle for a desired
exception. Existing `repair` requests continue to use the static path.

## From observations to decisions

1. `source_world` indexes syntax. The search queries parameter, reference and
   flow records. `world_execution` runs each original example with fresh module
   state. Expected answers stay in the parent. An incomplete baseline, or a
   baseline that already passes, produces no patch.
2. `world_constraints` compares the original observations with the examples and
   optional text predicates. `world_branch` generates operator, boundary, binding,
   argument, slicing and copying edits. Most targets must be on a failing path.
   A prelude can protect a mutable input before the first statement. The generator
   never reads expected values.
3. Search considers the first 512 generated edits before deduplication, ranks by
   cost and schema history, and tests up to `budget` (default and maximum 80).
   Every refutation moves its failing case to the front of the next trial.
   No additional expected outputs are invented. The checker uses the finite
   visible examples as its oracle.
4. The shared query engine finds the lowest cost among passing branches. A tie,
   an untested branch of equal or lower cost within the pool, or no passing
   branch produces no patch. A proposal is a unified diff. The source stays
   unchanged until a caller explicitly applies it.
5. `learn: true` records session-local wins and refutations by syntactic shape
   and edit type. The smoothed score is `(1 + wins) / (2 + wins + losses)`.
   It changes trial order within a cost tier. It cannot override a failing check,
   break a tie or invent new edit rules. Scores reflect visible examples only.
   The last 256 evidence rows survive source replacement. `reset` clears them.

| World collection | How to inspect a decision |
|---|---|
| `cases`, `contracts` | Find the argument values, expected result and grounded clauses. |
| `executions` | Follow bindings, observed input mutations and returns for the original and selected branches. Object numbers are local to one branch and case. The identity links to a static input when known. |
| `branches` | Read the proposed edit, cost, order of tested cases and outcome. Branch 0 is the original. |
| `checks` | Check all original and selected calls and the first failing case of each rejected candidate. A fitted alternative has its tested case IDs in `branches`. |
| `patterns` | Inspect the example fingerprint and schema evidence. |
| `repairs` | Inspect the selected byte spans in the original UTF-8 source. |

Existing scene, narrative and other observations remain queryable. A new source
replaces trial records. Captured values can be shortened for display. Mutation lines
are inferred at Python trace boundaries and may be imprecise, especially for recursive
or multi-operation lines. The tracer keeps at most 36 events per call and about
63 KB per experiment. Full comparisons happen before display truncation.

## Execution boundary

Only the explicit `experiment` interface launches Docker. There is no host execution
fallback. Searches run in a non-root, read-only, network-disabled container with no
project mounts, all capabilities dropped, a 192 MiB memory limit, one CPU and 16
processes. Each call gets a child process with a 250 ms wall timer and an address
space limit. The supervisor has a 100 second exchange deadline. This makes slow
code and timeouts a source of abstentions. The image contains only standard Python
for this purpose. Package imports, complex module initialization and many language
features are outside this interface. Treat Docker as a dependency with its own
trust boundary. Run untrusted projects on a dedicated isolated worker. Never
expose this endpoint to anonymous callers with access to a privileged Docker daemon.

```sh
python3 -BS -m unittest discover -s tests
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests
```
