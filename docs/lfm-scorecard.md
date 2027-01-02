# Comparing Cawl with LFM2-VL-3B

The [manifest](../benchmarks/lfm2-vl/targets.json) tracks **33 individual targets** and two derived multilingual means for the [LiquidAI/LFM2-VL-3B checkpoint](https://huggingface.co/LiquidAI/LFM2-VL-3B). Each check requires a strict improvement over both the published number and a matched run of that checkpoint. One lost language or a tie fails the gate. Missing scores stay missing. This is a comparison tool. It does not download models or run inference.

From the checkout, list the targets, compare a result file, or use the exit status in automation.

```sh
python3 -BS tools/lfm_scorecard.py
python3 -BS tools/lfm_scorecard.py results.json --json
python3 -BS tools/lfm_scorecard.py results.json --require-all
```

Without `--require-all`, a valid comparison exits 0 even with gaps. With it, an incomplete or losing suite exits 1. Invalid inputs exit 2. Scores retain their original units, with points for OCRBench and MME. JSON includes separate `over_published` and `over_paired` fields where comparisons are available.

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

The tool compares supplied metadata. It cannot authenticate files, reproduce hidden translations or detect a falsely declared full split. Different protocol hashes or an incorrect known split yield `unmatched`. Partial runs and unpaired scores cannot win. Keep the input JSON, protocols and item-level evidence alongside the report for review.
