# Typed relations in the shared world

**Cawl gained four MBPP+ solves and stayed flat on HumanEval+.** All four gains had been examined during the [earlier trace study](transfer-diagnosis.md). The new operators also transferred to six new synthetic tasks. This is evidence of reuse on related problems. It does not establish broader gains on unseen benchmarks.

| One attempt per task | Before | After | Net |
| --- | ---: | ---: | ---: |
| MBPP | 115/378 | 119/378 | +4 |
| MBPP+ | 88/378 (23.28%) | 92/378 (24.34%) | +4 |
| HumanEval | 89/164 | 89/164 | 0 |
| HumanEval+ | 84/164 | 84/164 | 0 |
| HumanEval+ with at most one parsed example | 56/164 | 56/164 | 0 |
| Separate composition probes | 8/16 | 14/16 | +6 |

## What changed

* **Relations.** A [typed program](../src/rulelab/relational/algebra.py) can align any supported number of columns, group observations by value, compare equality classes, project fields, filter, map and reduce. The same interpreter runs on observations in a world table and on inert Python examples. A separate renderer emits Python. Alignment pairs corresponding positions up to the shortest input. The table interface accepts up to 16 fields. The existing Python parser supports up to four parameters.
* **Type constraints.** [Search](../src/rulelab/relational/search.py) starts with the expected result type, rejects incompatible final actions, and checks what type the preceding projection must produce. An extremum can select either a record or its measured property. For text records, a numeric goal admits a maximum length while a text goal admits the record with that length. Empty sequences can contribute an unknown item type. Missing fields return an explicit unknown answer in direct table queries.
* **Learned grammar.** [Grounding](../src/rulelab/relational/grammar.py) tries 33 hand-defined primitives on each of 34 small [demonstrations](../src/rulelab/relational/relation_lessons.json), for 1,122 primitive trials. A demonstration teaches a phrase only when exactly one operator fits its observations. The lessons supply 114 distinct phrases. Five further demonstrations teach which way to compose across four connectors by testing both orders. The grammar is small and English-specific. The underlying roles and types are independent of Python syntax.
* **Limits.** A bounded search considers up to eight grounded meanings, paths of up to three distinct meanings and 48 final candidates. The order and vocabulary come from examples. The operations, search limits, scoring weights and type rules are explicit. The older learned ranking policy is unchanged. The new layer runs only for unanswered requests with parsed examples. It cannot repair previously submitted wrong answers. A Python candidate must satisfy all parsed examples and win uniquely.

## Try the same computation in two settings

Start `python3 -BS src/solve.py`. Paste the following requests one per line.

```json
{"world":{"observe":{"gauges":[{"left":5,"right":5,"backup":5},{"left":8,"right":6,"backup":6},{"left":2,"right":2,"backup":2}]},"relation":{"from":"gauges","fields":["left","right","backup"],"goal":"number","intent":"Count equal readings"}}}
{"text":"def register(left,right,audit):\n    \"\"\"Count equal positions.\n    register([2,3,4],[1,3,4],[5,3,7]) => 1\n    \"\"\""}
{"text":"Select types from synthesis_plans where matched = 1"}
```

The first request returns 2. The second produces Python using the same plan, `align / map agree / sum`. The third exposes the type path from rows of three numbers through agreement flags to a number. Table queries have no expected answers and use the highest uniquely supported interpretation. The synthesis path uses expected output types for planning and actual values for checking.

## What transferred

**MBPP+.** The new layer checked 240 plans across 67 previously unanswered requests. On 60, none matched the public example. It submitted seven new functions, bringing coverage from 168 to 175. Four passed both suites. All existing submissions were unchanged.

| Previously discussed case | Selected plan | What made the difference |
| --- | --- | --- |
| Mbpp/90 | `input / map size / high` | The numeric result type selects the longest length instead of a word. |
| Mbpp/142 | `align / map agree / sum` | Three columns use the same agreement operator as two or four columns. |
| Mbpp/257 | `project fields / second / first` | The ordering of the ordinal references identifies the returned fields. |
| Mbpp/272 | `input / map last` | A learned meaning for “rear” maps across the records. |

The other three selected programs fit their single public example accidentally. Mbpp/103 summed its arguments. Mbpp/564 and Mbpp/801 returned the number of arguments, a constant for a fixed signature. The generic words “number” and “count” were too weak to justify those operations. Future experiments should reject input-independent shortcuts and test hypotheses on examples that make the competing interpretations disagree.

**HumanEval+ was flat.** The new search checked 55 plans on 11 unanswered requests. None matched every example. Both revisions submitted 127 functions and their prediction files were byte-identical. Restricting search to the first parsed example also left predictions byte-identical, with 130 submissions, 60 base passes and 56 extended passes.

**The targeted probes show compositional reuse.** After the solver freeze I wrote [16 single-example tasks](../tools/relation_probes.py). Six new passes covered four-column agreement, four-way distinctness, pairwise equality masks, the highest row total across three columns, matching repetition patterns across different labels, and ordered projection of two fields from four inputs. The candidate still abstained on one projection involving the fourth ordinal. Both versions retained a faulty magnitude calculation that assumed a positive value existed.

An initial run on 24 generated inputs per task gave inconsistent outcomes on one unchanged row-selection program. I repeated the check using one execution per distinct program and input across both arms, yielding 9/16 and 15/16. Six additional edge inputs per task exposed the shared magnitude error. Requiring all 30 inputs gives 8/16 and 14/16. The sandbox checks input mutation and compares JSON values, so tuples travel as arrays. These probes share the project's vocabulary and are a targeted diagnostic. They are not an independent benchmark.

## Protocol and reproducibility

[Recorded results and traces](../benchmarks/typed-relations/results.json) compare baseline `02b0e5b` with candidate `598930e`. The two main baseline prediction files reproduced the prior study byte for byte. Each inference used a fresh CPU session with a three-second deadline and one response per prompt. Abstentions remain in the denominator. Prompts and prediction hashes were checked before grading. Raw MBPP used no external signature adapter. Both public benchmarks had informed earlier analysis. Neither benchmark's prompts, solutions, grader tests nor per-task grades were used as training examples. No dispatch by problem ID or function name was added.

EvalPlus 0.3.1 graded 385 distinct task and source pairs for MBPP+ v0.2.0 and 219 for HumanEval+ v0.1.10 including the restricted-example control. Identical sources on the same task shared a grade across arms. There were no lost passes, missing grades, inference errors or reported timeouts. The grader ran offline in disposable containers. As in the previous study, the rootless Docker host reported no cgroup driver. All 280 project tests passed with the optional Docker tests enabled.

For a fresh run use the [HumanEval+ setup](humaneval-plus.md#replay-from-git-history) through the Docker build to prepare a Python 3.12 environment `PY` with PyArrow, a new directory `OUT`, the public prompt cache, the HumanEval+ reference file and the offline grading image. Use a clone containing both revisions. The following commands keep inference and grading separate.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
git worktree add --detach "$OUT/baseline-engine" 02b0e5b
git worktree add --detach "$OUT/candidate-engine" 598930e
mkdir -p "$OUT/mbpp"
curl -fLsS --retry 2 https://github.com/evalplus/mbppplus_release/releases/download/v0.2.0/MbppPlus.jsonl.gz -o "$OUT/mb.gz"
gzip -cd "$OUT/mb.gz" > "$OUT/mbpp/official.jsonl"
python3 -BS tools/mbpp_inputs.py project "$OUT/mbpp/official.jsonl" "$OUT/mbpp/public.jsonl"
for suite in mbpp he first; do
  for arm in baseline candidate; do
    "$PY" -B tools/relation_trial.py "$OUT" --generate "$suite" "$arm"
  done
done
python3 -BS tools/relation_trial.py "$OUT" --grade-mbpp
python3 -BS tools/relation_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/relation_probes.py "$OUT" --paired > "$OUT/paired-probes.json"
python3 -BS tools/relation_trial.py "$OUT" > "$OUT/results.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests -v
```

To audit the evidence archive offline, run `python3 -BS tools/relation_trial.py .` in its extracted folder. This recomputes paired scores and validates saved checks without executing submitted code. The archive also preserves the initial unpaired probe logs.
