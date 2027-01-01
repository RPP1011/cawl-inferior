# Reading procedures from instructions

## Evaluation protocol

Use Microsoft's [TaskBench](https://huggingface.co/datasets/microsoft/Taskbench/tree/d12764a8fa650f49f50507a02c3e707c71c67621)
`improved.parquet` test files for daily life APIs, multimedia and Hugging Face
tools. Set aside the first 20 rows per file for understanding the format and
developing the grammar. Exclude these 60 from the scored trial. Lock the solver
before evaluating the remaining 17,271 rows.

* Each inference receives only the instruction and the domain-wide tool catalog.
  No tool count, per-example tool set, task decomposition, links or parameters go
  into the solver. Save the predictions and their digest before reading held-out
  labels. Score in a separate pass. Keep abstentions in the denominator.
* Compare with a single-action baseline using Cawl's existing tool name and
  description scoring. Measure exact tool sets, exact directed graphs and micro
  precision, recall and F1 separately for tool IDs and directed edges.
  Use the annotated tool graph, ignoring argument values and duplicate IDs.
  Report multi-tool requests separately. This is a local structural check,
  not the full official parameter or end-to-end execution metric.
* Test ongoing progress separately. Replay each of the previously published
  48 original formal problems with the stateful API. Stop partway, reopen the
  progress store, finish the plan, and check every transition and goal with
  Pyperplan. Confirmations in this replay are synthetic. Do not invoke any
  external tools or treat simulation as evidence of a real-world effect.
