# Comparing Cawl with LFM2-VL-3B

See [Cawl’s results on 15 public benchmarks](lfm-results.md) for measured scores, abstentions and controls.

The [manifest](../benchmarks/lfm2-vl/targets.json) tracks **33 individual targets** and two derived multilingual means for the [LiquidAI/LFM2-VL-3B checkpoint](https://huggingface.co/LiquidAI/LFM2-VL-3B). By default each check requires a strict improvement over both the published number and a matched run of that checkpoint. One lost language or a tie fails the gate. Missing scores stay missing. This is a comparison tool. It does not download models or run inference.

From the checkout, list the targets, compare a result file, or use the exit status in automation.

```sh
python3 -BS tools/lfm_scorecard.py
python3 -BS tools/lfm_scorecard.py results.json --json
python3 -BS tools/lfm_scorecard.py results.json --require-all
```

Without `--require-all`, a valid comparison exits 0 even with gaps. With it, an incomplete or losing suite exits 1. Invalid inputs exit 2. Scores retain their original units, with points for OCRBench and MME. JSON includes separate `over_published` and `over_paired` fields where comparisons are available.

## Comparing against published scores alone

Use `--published-only` for Cawl measurements with no local baseline run. Supply `baseline`, `cawl_revision` and `results`. Omit `lfm_revision` and each `lfm` block. In this mode the tool ignores local LFM data. A full split can win only when the result explicitly declares `"matches_published": true` and its Cawl score strictly exceeds the published target. Check dataset, split, prompt, scoring and access conditions before making that declaration. The tool can check the submitted metadata but cannot independently verify this claim.

A complete measurement with different or unverified conditions is `diagnostic`. A sampled run is `partial`. Neither counts as a win. See [Cawl's language measurements](lfm-run-language.md) for an example without a local LFM run.

```sh
python3 -BS tools/lfm_scorecard.py --published-only benchmarks/lfm2-vl/run-language.json
```

## Coverage and limits

- [Table 9](https://arxiv.org/html/2511.23404v1#S5.T9) reports the 12 vision tests, two multilingual means, MMLU and MMMLU. The [launch table](https://www.liquid.ai/blog/lfm2-vl-3b-a-new-efficient-vision-language-for-the-edge) gives MME to higher precision (2050.90, rounded to 2051 in Table 9), identifies MMMU validation and MMBench English dev, and reports GPQA at roughly 30% in prose. MMLU is rounded to 63% there. The seven model-card tests overlap the 12. Overall averages from different test mixes are excluded.
- [Table 16](https://arxiv.org/html/2511.23404v1#A4.T16) gives MMBench and MMMB in nine languages each. Liquid used GPT-4.1-mini translations. Use identical, versioned translations for both systems. Reconstructed translations establish a local comparison only. The two means are computed from the nine scores per dataset.
- [Appendix C](https://arxiv.org/html/2511.23404v1#A3) describes five-shot MMLU and seven-language, zero-shot MMMLU with constrained token scoring. A generated letter from Cawl differs from a logit-based protocol. Document the paired scoring method. The launch post does not identify the GPQA subset. Appendix C describes GPQA Diamond but does not establish the launch protocol for this checkpoint. Label the variant and retain the approximate flag.
- Liquid reports VLMEvalKit for vision and internal language evaluations. Pin the scorer revision, exact dataset, split, prompts, decoding, image preprocessing, translation files and judge. Compare the same tasks with the same access to tools. Do not use an answer key, task ID, hidden scene description or test-specific reader at inference. Count abstentions and failed inputs in the denominator. A win here records a point estimate. Publish uncertainty and evidence before claiming a robust improvement.

## Result format

Example with **invented values** for the schema only. Replace both revisions, evidence references, hashes, scores and counts with run data. Supply one entry per individual target. The CLI rejects duplicate IDs, submitted means and unknown rows.

```json
{
  "baseline": "LiquidAI/LFM2-VL-3B",
  "cawl_revision": "example-cawl-commit",
  "lfm_revision": "example-model-commit",
  "results": [{
    "id": "mmstar", "split": "test", "unit": "percent",
    "full_split": false, "expected": 1500,
    "cawl": {"score": 20, "scored": 10, "evidence": "runs/cawl.jsonl",
      "protocol_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
    "lfm": {"score": 50, "scored": 10, "evidence": "runs/lfm.jsonl",
      "protocol_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
  }]
}
```

Set `expected` to the full split size and `scored` to the number graded, including misses. Compute each SHA-256 from the same canonical protocol file, including ordered item IDs, dataset revision, prompts, tool policy and scoring settings. Keep model outputs and revision IDs outside this shared hash. Use `points` for the two raw point scales and `percent` otherwise. Preserve the official metric, including any normalization or F1 calculation.

The tool compares supplied metadata. It cannot authenticate files, reproduce hidden translations or detect a falsely declared full split. Different protocol hashes or an incorrect known split yield `unmatched`. Partial runs cannot win. Paired mode also excludes unpaired scores. Keep the input JSON, protocols and item-level evidence alongside the report for review.

## Cawl's first diagnostic

At `f8a5e44`, Cawl answered **4 of 14,042** public MMLU test questions correctly (0.0285%). The other 14,038 were abstentions. All four successes came from elementary mathematics. The self-contained wheel and an editable install with the local WordNet index and sense links produced identical decisions, routes and grades. The CLI received only the question and its choices, with a fresh session for each question.

The [record](../benchmarks/lfm2-vl/mmlu-diagnostic.json) shows where RuleLab stopped. It classified 13,853 requests as unknown, 72 as incomplete, 88 as events, 22 as records and 7 as Flow calculations. The four correct responses are included in these counts. Improving program search alone will have little effect on questions that never reach a supported interpretation.

This [public zero-shot protocol](../benchmarks/lfm2-vl/mmlu-protocol.json) differs from Liquid's five-shot evaluation. The [scorecard input](../benchmarks/lfm2-vl/diagnostic.json) identifies the target checkpoint and records only Cawl's measurement. It cannot establish a paired win. The solver does not receive subject names, item IDs or answer keys. Each row contributes the selected index, route and grade to the prediction digest.

Use DuckDB in the evaluator environment (tested with 2.0.1). The [runner](../tools/mmlu_diagnostic.py) verifies the input file digest and invokes the source interpreter by default. Pass `--cli /path/to/cawl` to evaluate an installed command.

```sh
mkdir -p data
curl -fL https://huggingface.co/datasets/cais/mmlu/resolve/b4f97952bba29f55186343a7693089e4261f3e22/all/test-00000-of-00001.parquet -o data/mmlu-test.parquet
python3 tools/mmlu_diagnostic.py data/mmlu-test.parquet > data/mmlu-result.json
cmp data/mmlu-result.json benchmarks/lfm2-vl/mmlu-diagnostic.json
python3 -BS tools/lfm_scorecard.py benchmarks/lfm2-vl/diagnostic.json
```

## What needs to improve

| Measured gap or requirement | Next experiment | Control |
|---|---|---|
| Language questions rarely produce a grounded interpretation | Teach RuleLab to turn questions and candidate claims into typed relations, retrieve source passages, then check entailment or contradiction against the same world. | Swap a relation or entity, permute the choices and withhold the supporting passage. Track coverage and wrong answers together. |
| Real images require open-ended object, text and layout recognition | Give the existing scene interface region proposals, OCR spans, coordinates and uncertainty from trained perception components. Let a partial reading request a higher-resolution crop. | On the same development images compare raw pixels, corrected observations and withheld images. [Earlier spatial trials](world-evaluation.md) show why this distinction matters. |
| Diagrams, quantitative reasoning and multiple images require alignment | Bind units, axes, labels and image identity to the same typed operations used on records. Preserve alternative bindings until evidence resolves them. | Swap legends, units and image order while holding the prompt fixed. |
| Instructions and multilingual generalization require more than English word lookup | Learn phrase-to-operation mappings from aligned examples and represent answer format constraints explicitly. | Keep entire languages, instruction templates and combinations out of training. Check semantic accuracy and formatting separately. |

Train on independent sources, freeze the interpreter, readers and resources, then evaluate both models on the same unseen examples. Preserve blind tests for capability claims. The public development results above can guide design. They cannot establish generalization on their own.
