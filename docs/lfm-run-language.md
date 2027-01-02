# Cawl language diagnostics against published LFM2-VL-3B scores

The [Cawl-only measurements](../benchmarks/lfm2-vl/run-language.json) use the runtime at `d932bfb` with the local WordNet index and links. The solver receives the question and ordered options in an independent session. It sees no item IDs, subject tags, answer keys, worked demonstrations or tools. Each response must select the correct index and matching answer text. An abstention counts as a miss.

| Evaluation | Correct | Abstentions | Cawl | Liquid report | Interpretation |
|---|---:|---:|---:|---:|---|
| [MMLU test](../benchmarks/lfm2-vl/mmlu-diagnostic.json) | 4 / 14,042 | 14,038 | 0.0285% | 62.70% | Full public test, zero-shot |
| [MMMLU test](../benchmarks/lfm2-vl/run-mmmlu.json) | 8 / 98,294 | 98,286 | 0.0081% | 53.37% | All seven reported locales |
| [GPQA Diamond](../benchmarks/lfm2-vl/run-gpqa.json) | 0 / 1,980 | 1,980 | 0% | ~30% on GPQA | All 198 questions, ten option orders each |

Liquid's [Appendix C](https://arxiv.org/html/2511.23404v1#A3) describes five-shot MMLU, zero-shot MMMLU, ten option orders on GPQA Diamond and constrained token scoring. Cawl can abstain and has no token logits. The [launch post](https://www.liquid.ai/blog/lfm2-vl-3b-a-new-efficient-vision-language-for-the-edge) leaves the GPQA variant unspecified. This run uses Cawl's standard multiple-choice presentation. The [earlier physics subset](../benchmarks/lfm2-vl/run-gpqa-physics.json) is recorded separately and excluded from the aggregate to avoid double counting. No LFM inference was used.

The MMMLU results are 0 Arabic, 1 German, 2 Spanish, 0 French, 1 Japanese, 1 Korean and 3 Chinese correct, each out of 14,042. Of all 98,294 requests, 98,276 took the unknown route, 15 reached a Flow calculation and 3 reached record reasoning. The equal split sizes make the pooled fraction equal to the mean of seven accuracies. Translations of a question are correlated.

## Reproduction

Use the [MMLU instructions](lfm-scorecard.md#cawls-first-diagnostic) for the English run. Its rerun matched the original result file byte for byte. The following commands use Python 3.11+ and the standard library. They download only benchmark files. [OpenAI MMMLU](https://huggingface.co/datasets/openai/MMMLU) and [Irving David Rein's GPQA](https://github.com/idavidrein/gpqa/tree/56686c06f5e19865c153de0fdb11be3890014df7) are pinned by revision. The GPQA data carry [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The authors supply the archive and access instructions in the same public release. The evaluator reads the data locally and exports aggregate results without benchmark text.

```sh
mkdir -p data/mmmlu data/gpqa
revision=325a01dc3e173cac1578df94120499aaca2e2504
for locale in AR-XY DE-DE ES-LA FR-FR JA-JP KO-KR ZH-CN
do
  file=mmlu_$locale.csv
  curl -fL "https://huggingface.co/datasets/openai/MMMLU/resolve/$revision/test/$file" -o "data/mmmlu/$file"
done
revision=56686c06f5e19865c153de0fdb11be3890014df7
for file in README.md dataset.zip
do
  curl -fL "https://raw.githubusercontent.com/idavidrein/gpqa/$revision/$file" -o "data/gpqa/$file"
done
python3 -BS tools/lfm_run_mmmlu.py data/mmmlu > data/mmmlu.json
python3 -BS tools/lfm_run_gpqa.py data/gpqa > data/gpqa.json
cmp data/mmmlu.json benchmarks/lfm2-vl/run-mmmlu.json
cmp data/gpqa.json benchmarks/lfm2-vl/run-gpqa.json
python3 -BS tools/lfm_run_gpqa.py --physics data/gpqa > data/gpqa-physics.json
cmp data/gpqa-physics.json benchmarks/lfm2-vl/run-gpqa-physics.json
python3 -BS tools/lfm_scorecard.py --published-only benchmarks/lfm2-vl/run-language.json
```

The [MMMLU](../benchmarks/lfm2-vl/run-mmmlu-protocol.json) and [GPQA](../benchmarks/lfm2-vl/run-gpqa-protocol.json) protocols pin input digests. The prediction digest covers each selected index, route and grade in evaluation order.

## Multilingual vision remains separate

Liquid reports 18 translated vision scores in [Table 16](https://arxiv.org/html/2511.23404v1#A4.T16), using GPT-4.1-mini translations of MMBench and MMMB. I found no matching nine-language releases in [Liquid's dataset catalog](https://huggingface.co/datasets?author=LiquidAI) or [its LFM2-VL evaluator](https://github.com/Liquid4All/VLMEvalKit_Liquid/blob/1f3547f4a02e4348091897674d5edc9d67298595/vlmeval/dataset/image_mcq.py). That evaluator links Parrot versions in a different language set. Those files cannot establish that the prompts match Liquid's translations. The 18 published scores and both means remain unmeasured here.
