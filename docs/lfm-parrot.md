# Public multilingual vision probes

These are six **Parrot** probes. Liquid's [Table 16](https://arxiv.org/html/2511.23404v1#A4.T16) uses GPT-4.1-mini translations across nine languages. [Parrot](https://huggingface.co/datasets/ATH-MaaS/Parrot-dataset/tree/e5e49062fb70c57d38571174c5f952030a15a166) provides Arabic, Chinese and Portuguese among those languages. Its dataset card describes differences in coverage across translations. Liquid's [public evaluator](https://github.com/Liquid4All/VLMEvalKit_Liquid/blob/1f3547f4a02e4348091897674d5edc9d67298595/vlmeval/dataset/image_mcq.py#L11-L39) lists these files, but does not identify them as the translations used for the published scores. These probes are excluded from published wins and both multilingual means.

**Cawl abstained on all 18,521 rows.** The [runner](../tools/lfm_parrot.py) uses the same NanoDet scene reader and Cawl inference path as the [vision runner](../tools/lfm_vision.py). Each row starts a new session. A private cache stores detections by image digest. The question includes the original hint when present. The solver receives the supplied option text in order. It sees no answer keys, language labels or benchmark identifiers. The evaluator uses the keyed option text as the exact target and counts missing answers as misses. It scores every row, including repeated images and rotated choices. Row accuracy differs from requiring every rotation of a question to pass.

The world route ran on 0 Arabic, 37 Chinese and 3,798 Portuguese MMBench rows. No answer emerged from any of those routes. [Language binding](../src/rulelab/language/reading.py) can choose this route for scene questions ending in an ASCII question mark. Route counts alone therefore say little about how much of each language Cawl understood.

| Public translation | Rows | Distinct images | Correct | Wrong | Abstentions |
|---|---:|---:|---:|---:|---:|
| MMBench Arabic | 4,121 | 1,071 | 0 | 0 | 4,121 |
| MMBench Chinese | 4,321 | 1,121 | 0 | 0 | 4,321 |
| MMBench Portuguese | 4,140 | 1,079 | 0 | 0 | 4,140 |
| MMMB Arabic | 1,980 | 1,551 | 0 | 0 | 1,980 |
| MMMB Chinese | 1,980 | 1,551 | 0 | 0 | 1,980 |
| MMMB Portuguese | 1,979 | 1,550 | 0 | 0 | 1,979 |

## Reproduce

The runtime is pinned to `4032d8c`. The [protocol](../benchmarks/lfm2-vl/parrot-protocol.json) records the Parrot revision and all six SHA-256 digests. The TSV files total about 608 MiB. Use an environment with Python 3.12, NumPy 2.3.5 and OpenCV 5.1.0, plus the NanoDet weights already used for the other vision runs at `data/nanodet.onnx`. The source filenames use `cn` for Chinese and the scorecard uses `zh`.

```sh
mkdir -p data/parrot
revision=e5e49062fb70c57d38571174c5f952030a15a166
for lang in ar cn pt
do
  for file in mmbench/mmbench_dev_$lang.tsv mmmb/mmmb_$lang.tsv
  do
    curl -fL "https://huggingface.co/datasets/ATH-MaaS/Parrot-dataset/resolve/$revision/$file" -o "data/parrot/${file##*/}"
  done
done
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B tools/lfm_parrot.py --data data/parrot --cache data/scene-cache > data/parrot.jsonl
cmp data/parrot.jsonl benchmarks/lfm2-vl/parrot-results.jsonl
python3 -BS tools/lfm_scorecard.py --published-only benchmarks/lfm2-vl/parrot-scorecard.json
```

Each [result record](../benchmarks/lfm2-vl/parrot-results.jsonl) includes detector input counts, route counts, outcomes and a digest covering the prediction, route and grade in file order. The [scorecard input](../benchmarks/lfm2-vl/parrot-scorecard.json) explicitly marks every comparison as diagnostic.
