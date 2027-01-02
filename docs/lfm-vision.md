# Cawl on ten public vision splits

Cawl received images through the existing [NanoDet reader](../tools/vision.py). The [main run](../benchmarks/lfm2-vl/vision-results.json) submitted detections to the shared world before asking the question. All **36,450 rows** were accounted for. The single-scene interface cannot represent multiple images jointly, so 1,151 rows with unsupported image counts are included as misses. An independent run with all detections withheld produced 36,450 abstentions. No Liquid model or answer judge ran.

## Results

| Split | Rows | Correct | Wrong | Abstained or unsupported |
|---|---:|---:|---:|---:|
| SEED-Bench image test | 14,233 | 77 | 298 | 13,858 |
| MMBench English dev, individual rotations | 4,377 | 4 | 40 | 4,333 |
| BLINK validation | 1,901 | 1 | 1 | 1,899 |
| RealWorldQA test | 765 | 0 | 3 | 762 |
| MathVista testmini | 1,000 | 0 | 1 | 999 |
| POPE test | 9,000 | 0 | 0 | 9,000 |
| MMMU validation | 900 | 0 | 0 | 900 |
| MME test | 2,374 | 0 | 0 | 2,374 |
| MMStar validation | 1,500 | 0 | 0 | 1,500 |
| MM-IFEval main prompts | 400 | 0 | 0 | 400 |

These are local diagnostics. The [scorecard](../benchmarks/lfm2-vl/vision-scorecard.json) uses the MMBench group score of **1/1,176**. Each question must pass every available choice rotation in its group. A single correct question accounts for four correct rows. The public splits, image processing, answer format and grading differ from Liquid's evaluation. MME, MM-IFEval and POPE receive zero local credit because there were no predictions. No external judge, partial credit, or forced yes/no selections were used. The zero for MM-IFEval describes coverage. Its public repack includes 287 auxiliary rows excluded from the 400 main prompts.

## Three ways information was lost

1. **Choosing an interpretation.** On POPE, the shared-world path abstained on every question. For example, on “Is there a person in the image?” the [language parser](../src/language.py) returns `present("there a person", "image")`. [SharedWorld.ask](../src/shared_world.py) asks the story to resolve that relation and stops before consulting the scene inventory. With identical pixels and questions, Cawl's existing direct `scene` interface scored **2,169 correct, 128 wrong and 6,703 abstentions**. Every nonempty answer was “yes”. Its reader treats a detection as positive evidence and cannot infer absence from a missing detection. This separate control cannot replace the main result.
2. **Expressing a value as a choice.** The world can return a count such as `1` when a choice says “one”. The score uses the actual output. In an extra grading pass, a digit string was converted to an integer and sent through RuleLab's existing [choice selector](../src/rulelab/language/reading.py) without the answer key. This raised SEED-Bench from 77 to 187 correct and MMBench from 1 to 5 correct groups. The control is reported separately. It cannot help when the model never computed a value.
3. **Representing the observation.** BLINK had 1,108 unsupported image counts and MMMU had 43. One image cannot establish a relation between views. Even with a single photo, the detector's 80 object categories omit most chart, document and diagram structure. For example, on one MathVista counting item the model counted 14 kites where the reference was 25.

## Reproduction

The frozen solver was `d932bfb` with local WordNet and sense links. The [runner](../tools/lfm_vision.py) uses the same [detector](spatial.md) without fine-tuning. The input files are [pinned by content](../benchmarks/lfm2-vl/vision-files.json). The [protocol](../benchmarks/lfm2-vl/vision-protocol.json) records the inputs, controls and split sizes. Use Python 3.11 or newer with NumPy, OpenCV and PyArrow (tested with Python 3.12.14, OpenCV 5.1.0 and PyArrow 27). Allow about 7 GB for the ten Parquet splits. Use a fresh cache per reader configuration.

```sh
mkdir -p data/lfm-vision
curl -fL https://huggingface.co/opencv/object_detection_nanodet/resolve/5bfd47077350a726ad440dd7bd1e1e35e8ebcfb2/object_detection_nanodet_2022nov.onnx -o data/nanodet.onnx
python3 tools/lfm_vision.py --data data/lfm-vision --cache data/lfm-cache --fetch > data/lfm-main.jsonl
python3 tools/lfm_vision.py --data data/lfm-vision --cache data/lfm-cache --blank > data/lfm-blank.jsonl
python3 tools/lfm_vision.py --data data/lfm-vision --cache data/lfm-cache --scene-only pope > data/lfm-scene.jsonl
```

Pass one or more split names such as `pope mmstar` to limit downloads and scoring. The reader caches individual detections by the SHA-256 of image bytes. Each item uses a new Cawl session. Only the host sees image bytes. The solver gets the observed scene, the prompt (including any supplied hint) and separate choice strings when present. The main run preserves options and instructions embedded in question text. This can affect routing, especially when the entire string does not end with a question mark. Only the grader sees answer keys. The decision digest covers the raw output, route and local grade for every row in order.
