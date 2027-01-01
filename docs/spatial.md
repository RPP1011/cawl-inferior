# Spatial questions and learned commands

The solver accepts either a small scene or an asset ID. Try the bundled example with the standard library.

```sh
python3 -BS tools/spatial_demo.py
python3 -BS tools/spatial_demo.py --walk "zup twice"
```

The first command asks whether the largest panel is left of the smallest. The second shows how a grammar learned from text travels to a new layout. Try the same experiment in `python3 src/solve.py`, one request per line.

```jsonl
{"teach":[["dax","left"],["zup","right"],["dax twice","left left"],["dax then zup","left right"]]}
{"scene":{"structure":{"panels":[{"position":[10,50],"size":[10,20]},{"position":[110,50],"size":[20,20]},{"position":[190,50],"size":[30,20]}]}},"run":"zup twice","start":"panel_1"}
{"scene":{"structure":{"panels":[{"position":[10,50],"size":[10,20]},{"position":[190,50],"size":[20,20]},{"position":[110,50],"size":[30,20]}]}},"run":"zup twice","start":"panel_1"}
```

The demonstrations teach the word `twice` with left. The inferred rewrite emits `right right` for the unseen command. In the first scene the two hops reach `panel_3`. In the second, swapping two positions makes the same command reach `panel_2`. The `grammar` field shows the rewrite and `steps` links each inference to its source objects.

## Where the rules meet the image

1. A host returns `structure.panels` with center `position` and `size` as width and height, or `instances` with `concept` and center `position`. All positions in one scene must share units. X increases rightward and Y downward. The boundary accepts up to 64 objects and ignores unrelated fields. Instance `color` and `score` and panel `role` are optional. A role is a supplied name. The rectangle reader detects no roles.
2. [spatial.py](../src/spatial.py) orders centers separately along x and y, and panels by area. It emits `dir` and `gt` facts between adjacent ranks. [World](../src/scene.py) handles inverse relations, walks and comparisons. A diagonal uses two independent projections. A step moves to the next rank along one axis, irrespective of the other coordinate.
3. [language.query](../src/language.py) parses ordinary questions. The adapter also recognizes simple scene counts, presence and two-panel shorthand. A learned `run` without `start` expands to a question, while one with `start` expands to up to 64 direction tokens. The grammar never executes arbitrary code.
4. A missing object, an ambiguous name, a tied comparison or an unsupported question returns a null answer. Missing detections cannot prove zero objects. Counts refer to detections. A neighbor query returns a stable ID within the supplied scene. The `objects` array links IDs to names, measurements and JSON paths. A scene has no effect on later questions.

```jsonl
{"scene":{"structure":{"panels":[{"position":[40,90],"size":[60,40]},{"position":[150,60],"size":[30,30]}]}},"question":"Is the larger panel left of the smaller one?"}
{"scene":{"instances":[{"concept":"blue star","position":[180,30]},{"concept":"red square","position":[40,150]}]},"question":"Where is the blue star relative to the red square?"}
```

These yield `yes` and `Northeast`. A string such as `"scene":"frame7"` requests `inspect_scene({"asset_id":"frame7"})` through the [tool protocol](tools.md). Resolve the identifier against a trusted host catalog. Return the scene as `content` with the matching call ID. A wrong ID cannot consume the pending request. Reset cancels it. The solver reads no user-supplied paths. The host chooses which reader to run.

## CPU image readers and evaluation

The optional host uses Python 3.12. Run from the repository root. The full download is about 330 MB. Inputs are pinned by revision and SHA-256 in [benchmark_vision.py](../tools/benchmark_vision.py). Omit `--download` to replay local files. Pass `--suite vsr` for the standard-library-only box diagnostic.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install numpy==2.3.5 opencv-python-headless==5.1.0.95 pyarrow==27.0.0
.venv/bin/python tools/benchmark_vision.py --download --outcomes data/vision.jsonl
.venv/bin/python tools/benchmark_vision.py --suite maps --fill-only
.venv/bin/python tools/diagnose_maps.py
.venv/bin/python tools/spatial_demo.py --image photo.jpg --model data/nanodet.onnx --question "How many people are in the photo?"
```

For the external [Heuristic Image Generation](https://github.com/RPP1011/heuristic-image-generation/tree/57f5bc96ba6f3398b5f04ca88014ed2cf30cacb6/latent_programs) reader, use a trusted checkout of revision `57f5bc96ba6f3398b5f04ca88014ed2cf30cacb6`. Its `shared_vocab/structure.py` and `panels.py` remain external. The example below assumes a sibling checkout. A full benchmark run with `--latent-programs` adds the panel-only VQA baseline and contrast tests.

```sh
LATENT=../heuristic-image-generation/latent_programs
.venv/bin/python tools/spatial_demo.py --image layout.png --latent-programs "$LATENT" --question "Is the larger panel on the left?"
.venv/bin/python tools/benchmark_vision.py --latent-programs "$LATENT" --outcomes data/vision.jsonl
```

## Measurements

| Evaluation | Initial | After measuring outlines | Meaning |
|---|---:|---:|---|
| SpatialMap test | 489/500 | 500/500 | Direct quadrant question |
| SpatialMap out of distribution | 485/500 | 500/500 | More objects per diagram |
| Mirrored test | 489/500 | 500/500 | Derived control with east and west reversed |
| Learned two-step walk | 491/500 | 500/500 | Derived task with the leftmost name supplied |

[SpatialMap](https://huggingface.co/datasets/rosieyzh/synthetic_spatialmap) uses clean diagrams. The reader learns mean color samples and silhouette templates from the first 100 training images using their vertical-order annotations. Each direct question receives only pixels and the last question sentence. Descriptions, object lists, options, solutions and annotated orders are excluded. Two extra checks reuse the same images. The navigation check supplies the annotated start name and scores the destination using horizontal order. Neither control adds new independent test images.

All 26 direct misses were abstentions. Holding detected positions fixed and substituting annotated names recovered every miss. The original fill mask confused pink circles with pink octagons. Including dark outlines while measuring hue from the fill fixed the problem without a special case for either shape. On 500 separate training images excluded from fitting, errors fell from 41 to 0 across 3,500 marks. The updated test scores are **post-diagnosis reruns**. New renderers and independent layouts are needed to estimate generalization.

| Other evaluation | Answered | Overall result | Median CPU time |
|---|---:|---:|---:|
| [Grounded VSR](https://huggingface.co/datasets/tomhodemon/grounded-visual-spatial-reasoning) | 513/513 | 373/513 correct | 0.08 ms |
| [VQAv2 validation sample](https://huggingface.co/datasets/Multimodal-Fatima/VQAv2_sample_validation) with [NanoDet](https://huggingface.co/opencv/object_detection_nanodet) | 29/1,000 | 13.5/1,000 points | 47.4 ms |
| Same VQAv2 sample with panel geometry only | 0/1,000 | 0 points | 15.1 ms |

* VSR uses annotated COCO boxes and labels. We selected eight relations out of 2,195 random-test captions, converted assertions to questions, and compared center positions. The relation set includes left, right, both side variants, above, below, over and under. Center order loses contact, depth and the frame of reference. This is a reasoning diagnostic.
* VQAv2 includes 982 distinct photographs. Only decoded pixels and the original question reach the solver. The optional neural detector supplies 80-class labels and estimated centers. Median color in the central half of a box gives a rough color estimate. No precomputed caption, tag, box or answer enters prediction. Cawl answered 22 counting and seven color questions. It abstained on 971, including all yes/no questions. The score uses leave-one-out agreement with ten human answers and simple normalization for colors and digits. It is a local diagnostic on a sample, with zero points for abstentions.
* The external panel reader answered 100, 87 and 0 of 100 synthetic two-panel trials at contrasts of 100, 25 and 8 intensity levels. Every answer was correct. It abstained on all 100 blank controls. An abstention is the desired result on a blank.
* Times come from an AMD EPYC 9V74 with one OpenCV thread. Image timings include decoding, detection, in-process tool exchange and answering. They exclude loading models and reading Parquet. Grounded VSR times only the scene request. The updated standard maps took 9.4 ms median.
