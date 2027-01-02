# Cawl on OCRBench and InfographicVQA

The existing OCR reader located text in most images. Cawl rarely answered the resulting questions. Across **3,801 questions**, both of its nonempty responses were wrong.

| Cawl run | Questions | Unique images | Score | Wrong | Abstained | Reader errors |
|---|---:|---:|---:|---:|---:|---:|
| [OCRBench test](../benchmarks/lfm2-vl/ocr-ocrbench.json) | 1,000 | 930 | 0 points | 0 | 1,000 | 0 |
| [InfographicVQA validation](../benchmarks/lfm2-vl/ocr-infovqa.json) | 2,801 | 500 | 0% ANLS | 2 | 2,790 | 9 |

Both benchmarks used the shared world and a fresh session per question. With zero objects in the scene, Cawl abstained on every question. There is no prior paired result for measuring a regression.

## Where the information went

| Questions grouped by dataset | At least one retained label | More than 64 lines | Reference present in a retained line |
|---|---:|---:|---:|
| OCRBench | 915 | 109 | 305 |
| InfographicVQA | 2,792 | 2,097 | 1,073 |

The 64-object limit affected about three quarters of the infographic questions. Even when a reference appeared in a retained line, Cawl earned no credit. The [scene reader](../src/spatial.py) represents lines as named points and can answer questions about counts, presence and relative position. It lacks a general operation for locating a field by its label and reading the associated value. A higher OCR limit alone would leave that problem open.

Tesseract exceeded its existing 30-second timeout on one infographic shared by nine questions. Those nine misses remain in the denominator. Retrying that image with one worker and repeating inference on the full split produced identical scene and prediction digests.

## Reproduction

The [evaluator](../tools/lfm_ocr.py) verifies every source file against its pinned protocol ([OCRBench](../benchmarks/lfm2-vl/ocr-ocrbench-protocol.json), [InfoVQA](../benchmarks/lfm2-vl/ocr-infovqa-protocol.json)). Use the evaluation code at `a4b5aeb`. Cawl, the decoder and the scene reader are unchanged from the evaluated `d932bfb` checkout. The local WordNet index and its relation links were installed.

The run used Python 3.12.14, DuckDB 2.0.1, OpenCV 5.1.0, NumPy 2.3.5 and Tesseract 5.5.0 with English data. The English model SHA-256 was `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`. OCR outputs can vary by reader version and timeouts can vary with hardware load. The initial image preparation used two workers for OCRBench and up to four for InfographicVQA, each limited to one Tesseract thread. Start a fresh scene cache for a different reader.

```sh
export OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
mkdir -p data/lfm-ocr
for dataset in ocrbench infovqa; do
  python3 tools/lfm_ocr.py "$dataset" data/lfm-ocr --download --cache data/lfm-ocr/scenes > "data/lfm-ocr/$dataset.json"
  cmp "data/lfm-ocr/$dataset.json" "benchmarks/lfm2-vl/ocr-$dataset.json"
done
python3 -BS tools/lfm_scorecard.py benchmarks/lfm2-vl/ocr-scorecard.json --published-only
```

## How the test works

The [decoder](../tools/vision.py) reads each image at native resolution. The [existing OCR reader](../tools/diagram_readers.py) runs Tesseract in sparse-text mode, groups words into lines, filters labels and retains the first 64 with their center coordinates. The reader sees no question or reference. A digest of the image bytes allows reuse across questions on the same image.

Each question starts a new JSON Lines session with `reset`, an OCR observation in `world.scene` and the original question in `world.question`. The empty-scene control repeats the question with zero objects. Cawl receives no answer choices, OCR annotations, task names or item IDs. The evaluator reads references after inference. An error or abstention scores zero. The [scorecard input](../benchmarks/lfm2-vl/ocr-scorecard.json) marks these runs as diagnostics because Liquid used VLMEvalKit and the equivalence of dataset conversions and prompt formats is unconfirmed. No paired LFM run was performed.

OCRBench awards one point per answer containing a reference after the category's normalization. InfographicVQA uses average normalized Levenshtein similarity (ANLS), reported as a percentage. It takes the best reference match and drops similarities below 0.5. The protocol files link the exact scoring conventions. Each record includes deterministic digests of scenes and predictions. The substring diagnostic counts a question once if one retained OCR line contains a nonempty reference after lowercasing and trimming the reference. Short or coincidental matches can inflate this count. It does not measure OCR accuracy.
