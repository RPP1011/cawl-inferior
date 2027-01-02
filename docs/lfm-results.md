# Cawl on 15 language and vision benchmarks

Cawl answered **4 of 14,042 MMLU questions** correctly. It abstained on every other question. The [trace audit](mmlu-audit.md) found that 99.32% of questions never became an executable program. On POPE, even a successful object detection could go unused when Cawl interpreted the question as a story.

Only Cawl ran. Its inference code stayed fixed at `d932bfb`. The [published figures](../benchmarks/lfm2-vl/targets.json) come from Liquid's [technical report](https://arxiv.org/html/2511.23404v1#S5.T9) and [launch post](https://www.liquid.ai/blog/lfm2-vl-3b-a-new-efficient-vision-language-for-the-edge). They provide context. The prompts, public splits and graders differ, so **none of these runs establishes a matched comparison**.

## Scores

The denominator includes abstentions and unsupported inputs. The observations column highlights selected counts. MMBench counts question groups and GPQA counts presentations. MME and OCRBench use raw points. InfoVQA uses average normalized Levenshtein similarity (ANLS) scaled to 100.

| Public split | Scored units | Cawl | Liquid published | Observations |
|---|---:|---:|---:|---|
| MMLU test | 14,042 | 0.0285% | 62.7% | 4 correct, 14,038 abstentions |
| MMMLU test, seven languages | 98,294 | 0.0081% | 53.37% | 8 correct, 98,286 abstentions |
| GPQA Diamond | 1,980 | 0% | ~30% | 198 questions × 10 orders, all abstentions |
| SEED-Bench image test | 14,233 | 0.5410% | 76.55% | 77 correct, 298 wrong |
| MMBench English dev | 1,176 | 0.0850% | 79.81% | 1 group passed every rotation, 4 of 4,377 rows correct |
| BLINK validation | 1,901 | 0.0526% | 51.03% | 1 correct, 1 wrong, 1,108 unsupported |
| RealWorldQA test | 765 | 0% | 71.37% | 3 wrong |
| MathVista testmini | 1,000 | 0% | 62.2% | 1 wrong |
| POPE test | 9,000 | 0% | 89.01% | All abstentions |
| MMMU validation | 900 | 0% | 45.33% | 43 unsupported, remaining questions unanswered |
| MMStar validation | 1,500 | 0% | 57.73% | All abstentions |
| MME test | 2,374 | 0 points | 2050.9 points | All abstentions |
| MM-IFEval main | 400 | 0% | 51.83% | All abstentions, no judge |
| OCRBench test | 1,000 | 0 points | 822 points | All abstentions |
| InfoVQA validation | 2,801 | 0% | 67.37% | 2 wrong, 2,790 abstentions, 9 reader errors |

* **[Language](lfm-run-language.md)** used the standard multiple-choice interface with local WordNet and sense links, without examples. Liquid describes five-shot MMLU and constrained token scoring. Its launch post gives an approximate GPQA score without specifying the variant.
* **[Vision](lfm-vision.md)** used NanoDet and the shared world. Cawl answered 425 of 36,450 rows, with 82 correct and 343 wrong. Removing detections reduced answers to zero. In total, 1,151 rows needed more images than the interface could represent. The grader counted these as misses. A zero on a judge-dependent benchmark indicates no local credit. No external judge ran.
* **[Reading text in images](lfm-ocr.md)** used Tesseract and positioned lines as world observations. One InfoVQA image timed out twice, affecting nine questions counted as misses. On 1,073 questions, at least one reference string appeared inside a retained line. These matches can be incidental. Cawl did not identify and return the requested field.
* **[Multilingual vision](lfm-parrot.md)** remains separate. Cawl abstained on 18,521 rows across six public Parrot translations. We could not verify equivalence to Liquid's 18 translated tests. Their scores and the two means stay unreported.

## Where Cawl loses the answer

| Evidence already available | What the interpreter did | Independent control |
|---|---|---|
| Samantha owns 342 cards. Perry owns 184. | It recognized both owners and dropped the comparison at “than Perry”. No difference was computed. | Giving Cawl `342 - 184` yielded 158 and selected the correct option. |
| The Wikipedia index describes the Great Red Spot. | The question asking for its planet produced no retrieval query. | An explicit lookup returned Jupiter. Across 152 astronomy questions, supplying retrieved evidence changed zero final answers. |
| The scene contains detected objects. | On “Is there a person in the image?” it treated “there a person” as a story entity and stopped before consulting detections. | On the same POPE inputs the direct scene interface produced 2,169 correct, 128 wrong and 6,703 abstentions. All answers were “yes”. |

These controls are excluded from the scores. They expose a specific gap between having evidence and using it. The next experiment should test whether RuleLab can form competing typed queries from the same input and check each against the world. For example, the card question needs two ownership queries followed by a difference. A test should check the proposed operations as well as the final number, including cases with reversed owners and missing quantities.

## Evidence and reproduction

Each linked report above includes the runner, pinned inputs and reproduction commands. The [scorecard](lfm-scorecard.md) can also read the checked-in summaries without downloading data or loading a model.

```sh
for run in run-language vision-scorecard ocr-scorecard
do
  python3 -BS tools/lfm_scorecard.py --published-only "benchmarks/lfm2-vl/$run.json"
done
```
