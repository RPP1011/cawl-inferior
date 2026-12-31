# Evaluation

[Full comparison](../docs/assets/benchmarks.png) · [Scores](../benchmarks/results.csv) · [Per-item outcomes](../benchmarks/outcomes.csv) · [Source size](usage.md)

The table reports our runs on the samples below. A score is a count of correct answers unless a specific metric is shown. The rows combine results from different solvers. The 374 KB figure covers the rule-learning and reasoning core. Retrieval, Python synthesis and semantic data add to that size.

## Headline comparisons

| Task | Sample | Cawl Inferior | Comparison protocol |
|---|---:|---:|---|
| [BBH](https://github.com/suzgunmirac/BIG-Bench-Hard/tree/main/bbh) | 276 | 194 | 12 examples from each of 23 fixed-choice tasks. Cawl produced an answer and the language models ranked choices by log probability. The task formats informed parser design. |
| [bAbI](https://arxiv.org/abs/1502.05698) | 320 | 320 | 16 examples from each English task. Cawl tracked explicit state. Models saw three training demonstrations per task. |
| [SCAN](https://github.com/brendenlake/SCAN) | 128 | 128 | 32 commands per split. Cawl generated exact sequences. Models saw the same demonstrations and ranked four equal-length sequences. |
| [SICK](https://zenodo.org/records/2787612) | 512 | 411 | Three-way entailment. Structure rules were developed on trial examples. |
| [PAWS-Wiki](https://huggingface.co/datasets/google-research-datasets/paws/tree/main/labeled_final) | 512 | 406 | Paraphrase classification. Structure rules were developed on validation examples. |
| [HumanEval](https://github.com/openai/human-eval) | 164 | 54 | Cawl searched a library of operations and checked candidate functions against examples. Each model generated once in chat mode. The strongest comparison model passed 52. |

For SICK and PAWS we tried several model prompt formats, including development-set label calibration, and kept the best format per model for each suite. The baselines are the instruction-tuned versions of SmolLM-360M, SmolLM2-360M and Qwen2.5-0.5B. These comparisons describe the recorded runs. The systems have different search budgets and the scores differ across tasks. Across the 1,536 multiple-choice items in panel A, Cawl scored 44.3% and the three models scored 48.0%, 46.7% and 52.0%, respectively.

The [outcome file](../benchmarks/outcomes.csv) contains only sample IDs and binary judgments. Run the tests below to recalculate the six totals for all four systems. Model weights, benchmark questions and answer keys are external. Neural baselines are archived judgments.

## Reproduce results

```sh
python3 -m unittest discover -s tests
python3 tools/clarify.py
```

The second command generates 48 small languages with ambiguous operator precedence. Each receives one clarification. Predictions on the remaining 528 combinations improve from 264 to 528 correct.

For SCAN, point the script at a [local dataset checkout](https://github.com/brendenlake/SCAN). The default command uses the full jump split. With seed 1024 it selects 31 examples from 268 short commands and solves all 7,706 test commands. Use `--table` for the 128-item sample above. Each split is learned independently.

```sh
python3 tools/scan.py data/SCAN --table
python3 tools/scan.py data/SCAN
python3 tools/scan.py data/SCAN --split length
```

For the other tasks, supply the original files locally. The bAbI script expects the archive containing `tasks_1-20_v1-2/en/`. HumanEval checks the SHA-256 digest of each generated function against the exact source from the scored run. It never executes the generated code. The 54 passes come from the original isolated test runs. For BBH, use the [full configuration](resources.md). SICK and PAWS need the semantic tables. PAWS also needs `pyarrow` to read Parquet.

```sh
python3 tools/replay.py bAbI data/babi.tar.gz
python3 tools/replay.py HumanEval data/HumanEval.jsonl.gz
python3 tools/replay.py BBH data/BIG-Bench-Hard/bbh
python3 tools/replay.py SICK data/SICK.zip
python3 tools/replay.py PAWS data/labeled_final/test-00000-of-00001.parquet
```

## PyBot comparison

The [capability table](assets/pybot.png) measures complete systems with their supported inputs. “Yes” means at least one case succeeded. The sampled BBH, bAbI and SVAMP rows use smaller samples than the main figure. The original PyBot also supplies some Cawl responses. On 160 SmolTalkBench conversations, 80 final responses were identical.

The last seven rows use new ability probes. Both systems received formulas and Python tasks as text. For the five other probes we used Cawl's teaching, grouping and word-learning functions and PyBot's chat interface. In a separate text-only control Cawl scored 0/12 on each of those five probes. The table measures access to working capabilities across both systems.
