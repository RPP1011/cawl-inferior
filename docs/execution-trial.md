# First executable repair trial

Freeze inference before inspecting the individual programs, issue examples or held-out results.
No per-project edits, learned history, benchmark names, gold patches, corrected programs or
test files enter the search. Each problem gets an empty session. Keep the full denominator.

* [QuixBugs](https://github.com/jkoppel/QuixBugs/tree/4257f44b0ff1181dedaedee6a447e133219fcebf).
  Run all 31 Python tasks with JSON cases. The other nine of the 40 problems are outside
  this interface. Use the first ceil(n/2) cases in file order as examples. Predict at most
  one patch. Save every prediction before grading any on the remaining cases. Compare
  JSON values, including order, mapping Python tuples and iterators to arrays.
  Count repairs only when the original fails a visible case, the edit passes every visible
  and held-out case, and the original fails at least one held-out case. Report weaker
  outcomes separately. Published examples are a small test set, no proof of correctness.
* [SWE-bench test](https://huggingface.co/datasets/princeton-nlp/SWE-bench/tree/e48e2bd1e9fecd5bbd641e9414ac59da9f2e69f6).
  Use all 1,542 issues sharing neither ID nor base revision with Verified or Lite test.
  Measure how often reports alone provide at least two distinct literal calls to one
  unambiguous function with explicit desired outputs. Current behavior printed in a
  transcript is insufficient. Attempt eligible cases at their base commits. Only official
  harness passes count as resolved. Report coverage separately from grading.

Download the GitHub tarball from `https://codeload.github.com/jkoppel/QuixBugs/tar.gz/4257f44b0ff1181dedaedee6a447e133219fcebf`
to `data/quixbugs.tar.gz` and the dataset's `data/test-00000-of-00001.parquet` to
`data/swe-original.parquet`. `tools/execution_split.py` verifies the snapshots and
reads only the selected fields. Prior SWE-bench snapshots follow `tools/fresh_swe.py`.
