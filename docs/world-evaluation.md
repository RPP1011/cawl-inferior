# Shared-world evaluation

**Cawl followed changed roles on a fixed map.** On 479 of 500 maps it answered correctly both before and after the warehouse and hospital switched symbols. On unfamiliar drawings, it followed a parcel through all three stages correctly in only 596 of 1,600 cases. Giving it the correct object names and centers recovered all 1,600 sequences.

## External benchmark runs

| Evaluation | Correct | Wrong choices | Abstained | Overall |
|---|---:|---:|---:|---:|
| SpatialEval Spatial-Map | 1,185 | 0 | 315 | 79.0% |
| SpatialEval Maze-Nav | 1,500 | 0 | 0 | 100% |
| Chartography public samples | 0 answered | — | 2 | Unjudged |

These are local runs on selected sections. They are not scores for the entire benchmarks. Abstentions count as misses for SpatialEval. Chartography is reported by coverage.

### SpatialEval

We used the original [SpatialEval](https://huggingface.co/datasets/MilaWang/SpatialEval/tree/59ce0450bf65ae8dfa3590062442cf642474d7fe) VQA questions, images and multiple-choice options. We evaluated the complete Spatial-Map and Maze-Nav sections. Spatial-Grid and Spatial-Real were outside this run. The prompts and two image examples were inspected while implementing the readers and question grammar. This measures task-specific rules. The separate text-only and vision-plus-text splits were excluded because descriptions can supply the spatial layout.

The [adapter](../tools/benchmark_spatialeval.py) splits the question and options, converts the written maze legend into ordinary binding sentences, and grades a unique selected option against `oracle_option`. Answer keys are only used in grading. [Image readers](../tools/diagram_readers.py) receive pixels alone. The reader is selected by section. Observations are cached by image digest across repeated questions. There are 500 distinct map images and 459 distinct maze images. Question counts therefore exceed independent image counts.

| Question family | Correct out of 500 |
|---|---:|
| Direction between two named marks | 479 |
| Select a named mark in a quadrant | 472 |
| Count marks in a direction | 234 |
| Count right turns in a highlighted path | 500 |
| Count all turns | 500 |
| Compare start and exit positions | 500 |

Tesseract reads labels above colored components. The map grammar handles quadrant counts. It did not recognize 262 cardinal counting prompts. We retained the first score. A uniform random choice would average 25% on the map questions. Maze questions use saturated square cells, the same legend and repeated templates. The solver reads a highlighted path and counts its turns. It does not search for a route through an unmarked maze. Uniform random choice would average 33.3% on this section.

Removing the pixels left Cawl unable to answer any of the 3,000 questions. Removing the legend also left all maze questions unanswered. These checks demonstrate dependencies in the implementation. A system could memorize a fixed legend, which is why the following controls change it.

### Derived role swaps on SpatialEval images

These are [new questions and interventions](../tools/legend_control.py) scored separately from the original tasks.

* For every map bearing question, the two printed names were assigned to the hospital and warehouse in both orders. A truck started at the warehouse. The question and image were held fixed. Reversing the original compass direction supplied the second target. Cawl got both directions right on **479/500 pairs**.
* For each of 500 maze paths we swapped the text bindings S and E and kept the pixels, path color and right-turn question fixed. The new right-turn count equals the original total minus the original right-turn count. This test used free responses since the new answer may be absent from the options. Cawl got both versions right for all 500 paths, including **315/315 where the target changed**.
* With either the image or the role bindings withheld, Cawl answered none of the control questions. This is separate from the paired accuracy.

### Chartography

[Surge AI Chartography v1.1](https://huggingface.co/datasets/surgeai/Chartography-v1.1/tree/af22460580c2e04317a5c0050893d80d4078b936) publishes two of 100 tasks. The [local runner](../tools/benchmark_chartography.py) uses their original prompt text up to the file-output instruction, and their chart PNGs. Each prompt was run independently with OCR labels and with the external panel detector. Both OCR inputs exceeded the 64-object limit and were truncated. The panel reader returned no panels. The current world lacks curve identification, calibrated axes and interpolation rules. Both readers abstained on both samples. No answer was submitted to a judge, and no official Harbor result is claimed. The remaining 98 tasks require access from Surge AI. No tasks, charts or gold answers are bundled here.

## Controlled image and story test

[benchmark_world.py](../tools/benchmark_world.py) is a locally designed stress test. We froze the code before scoring. It uses a different drawing routine from the one that produced the template-fitting data. The seed is 382799. Each of 100 independent groups has four arrangements of the same five marks, crossed with four text variants. The question stays constant within each family. For each fixed image or fixed story, all four possible answers occur exactly once. This is checked programmatically. A deterministic system relying on a single input can score at most 25% on a family. The 1,600 cases are paired variants, not independent drawings.

| Task | Correct from pixels | Wrong | Abstain | Correct with exact marks |
|---|---:|---:|---:|---:|
| Truck bearing after reading the legend | 1,052 | 0 | 548 | 1,600 |
| Learned two-step walk to a named landmark | 1,052 | 324 | 224 | 1,600 |
| Parcel after pickup | 1,052 | 0 | 548 | 1,600 |
| Parcel after handoff | 1,052 | 0 | 548 | 1,600 |
| Parcel after the new holder moves | 1,052 | 0 | 548 | 1,600 |

The shared marks and permutations give the same individual success totals. Scoring the entire sequence is stricter. The parcel had to be located correctly after each event in the same session. This yielded **596/1,600 (37.25%)** with pixels and **1,600/1,600** with exact visual observations. The supplied observations include only marker names and centers. The legend and events are still required.

Removing either pixels or the legend led to complete abstention. Removing movement and custody sentences only affected the truck and parcel tasks. The learned walk still had its starting point and legend. All emitted answers were checked for evidence from both text and the observation. Numerical results do not demonstrate broad language or chart comprehension.

## Reproduce

Use the [CPU setup and pinned external panel reader](spatial.md). These scripts require the optional OpenCV, NumPy and PyArrow packages. For OCR install Tesseract with English data. We used Tesseract 5.5.0, Python 3.12, NumPy 2.3.5, OpenCV 5.1.0 and PyArrow 27.0.0. Tesseract versions may change results. Use a fresh cache when changing OCR or reader code.

```sh
python3 -BS -m unittest discover -s tests
.venv/bin/python tools/benchmark_spatialeval.py --download --cache data/ocr-v1 --outcomes data/external.jsonl
.venv/bin/python tools/legend_control.py --cache data/ocr-v1
.venv/bin/python tools/benchmark_chartography.py --download --latent-programs ../heuristic-image-generation/latent_programs
.venv/bin/python tools/benchmark_vision.py --download --suite maps
.venv/bin/python tools/benchmark_world.py --outcomes data/world.jsonl
```

Omit `--latent-programs` to run Chartography with OCR alone. The two SpatialEval shards total about 712 MB. The scripts pin Hugging Face revisions and validate downloads. Use the same reader cache only with trusted files.
