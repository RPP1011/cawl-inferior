# Which phrases does Cawl understand?

Run `python3 -BS src/solve.py`. Send these requests in one session.

```jsonl
{"world":{"phrases":"Is the running average less than or equal to the rolling maximum?"}}
{"text":"Select phrase from phrase_coverage where unknown_combination = true"}
{"world":{"collection":"phrase_coverage"}}
```

All the words pass the word check. The phrase check returns `["running average", "less than or equal to"]`. Cawl has learned `rolling maximum` as `running_high`. It only recognizes `average` inside the first phrase and `less than` and `equal` inside the second one.

For ambiguous requests, [compare predictions and supply an example](sense-trial.md). The session exposes dictionary proposals in `synthesis_meanings`, their checks in `grammar_evidence` and verified lessons in `grammar_bindings`.

## Inspect the actual program interpretation

```jsonl
{"text":"def analyze(xs):\n    \"\"\"Return the running average of positive numbers.\n    analyze([1]) == 1\n    \"\"\""}
{"text":"Select phrase from synthesis_phrases where status = unknown"}
{"text":"Select phrase from synthesis_phrases where status = matched"}
{"world":{"collection":"synthesis_phrases"}}
```

The single example accepts a plain mean. The report keeps both the unsupported phrase `running average` at tokens [2, 4) and the narrower matched operation `average` at [3, 4). The inner match can therefore coexist with a warning about the outer meaning. Each occurrence has its own zero-based start and exclusive stop.

The [phrase check](../src/world_phrases.py) uses whole forms from the relation grammar, operator demonstrations and learned comparison patterns. Full session lessons retain word order and connecting words. It also reads measurements and negation from the numeric grammar. A dictionary match alone is `recognized`. For a numeric flow, `unbound` means a known form was left out, `matched` means the flow passed its displayed examples, and `contradicted` means that flow failed at least one. Other solver routes may reach a different result.

An `unknown` span lacks a complete reading. `fragments` lists smaller readings. `unknown_combinations` singles out multiword gaps where none of the individual tokens appeared on the word warning list. The full rows are in `trace.encoding.phrases`. A standalone inspection updates `phrase_coverage` and `word_coverage` together. With the [optional WordNet index](typed-binding.md), `world.vocabulary` returns the words left unrecognized after dictionary lookup. `program_unknown` preserves the original list of program vocabulary gaps. The phrase audit still tests whole operations.

Segmentation uses explicit punctuation, grammatical boundaries, learned modifiers and a six-token limit on ordinary unmatched runs. It is approximate. It can overgroup or split phrases, and a phrase may have support in other parts of Cawl. The diagnostic does not change ranking, teach a new meaning or reject a program. It scans up to 160 tokens and reports clipping in `phrases_truncated`.

### Replay

The [phrase audit](../benchmarks/phrases/results.json) found a multiword gap on 350 of 507 recorded prompts. **51** prompts contained a gap that escaped individual word warnings, including 14 HumanEval and 37 raw MBPP prompts. Two scans were truncated. Another 35 prompts had no program review. These are diagnostic counts, not judgments of correctness. All 542 replies and submission decisions matched the previous run. We did not regrade identical programs.

Use the prior output directory described under [Reproduce](#reproduce) as `$OUT`. For a new run, set `$NEW` to an empty directory. For offline verification, omit `--generate` and its path and use the saved phrase outputs as `$NEW`.

```bash
git worktree add --detach "$NEW/engine" 8844efe
"$PY" -B tools/phrase_trial.py "$NEW" "$OUT" --generate "$NEW/engine"
```

## Inspect individual words

The [word check](../src/world_vocabulary.py) reports individual forms missing from Cawl's program grammar.

```jsonl
{"world":{"vocabulary":"Sum the QUORP values with quorp."}}
{"text":"Select count from word_coverage where status = unknown"}
{"teach_operator":{"phrase":"quorp","items":[[2,7,1],[9,3,5]],"expected":[7,3]}}
{"world":{"vocabulary":"Sum the QUORP values with quorp."}}
```

The first answer is `["quorp"]` and the count is `[2]`. The examples identify the second field. The last answer is `[]`. A reset removes the new association. The check itself teaches nothing.

## Inspect a program request

```jsonl
{"text":"def analyze(sparks):\n    \"\"\"Sum the positive florps from sparks.\n    analyze([1,-2,3]) == 4\n    \"\"\""}
{"text":"Select word from synthesis_words where status = unknown"}
{"text":"Select word from synthesis_words where status = matched"}
{"world":{"collection":"synthesis_words"}}
{"world":{"collection":"synthesis_obligations"}}
```

Here `florps` has no entry. Cawl can still bind `positive` and `sum`. The collection `word_coverage` holds the latest standalone inspection. `synthesis_words` belongs to the latest recorded program review. Each row contains the case-folded word, first zero-based token position, occurrence count, source, possible reading, flow operation and whether the chosen expression recorded a matching cue.

| Status | What the evidence supports |
| --- | --- |
| `unknown` | No entry, role or selected expression cue in the inspected vocabulary |
| `defined` | A dictionary sense covers this word, but the program vocabulary has no reading for it |
| `cue` | A heuristic cue appears on the selected expression path, with no other recognized role |
| `recognized` | Vocabulary entry outside an inspected numeric flow |
| `unbound` | A known word without a bound operation in that flow |
| `matched` or `contradicted` | A clause uses this word and the whole flow passed or failed the public examples |
| `context`, `literal`, `parameter` | Common wording, syntax, a type name, a number or an argument |

The vocabulary combines learned operator evidence, relations, grouping, comparison attributes and session entries with explicit context, type, number and comparator words. Cue evidence covers recorded composition paths only. Words are grouped by spelling, so different senses of one word can share a row. `synthesis_readings` retains separate token ranges for the numeric grammar. The scan covers 160 tokens, displays up to 96 characters per word and exposes `truncated`. Standalone requests accept up to 3,000 characters. This can flag ordinary English words and miss unknown senses of familiar words.

## Three examples

- **HumanEval/72** requires both a palindrome and a weight limit. The recorded instruction has `q=sequence[number], w=number` and target `flag`. Both `balanced` and `palindromic` are unknown. Cawl reads `sum`, `equal` and `maximum` as `sum`, `agree` and `high`. It binds none of them. The chosen expression keeps elements occurring once, compares each with the limit and tests for one distinct survivor. The four examples happen to match. On `[2,2]` with limit `4`, the first step discards both items, so the program returns false for a balanced object within the limit.
- **HumanEval/4** binds absolute value and mean but omits subtraction of the mean. The flow fails the example. A separate expression gets the correct answer. The reported contradiction belongs to the flow.
- **HumanEval/3** includes the unknown words `bank` and `account`. The required steps still bind correctly. `balance` implies a running sum, `below zero` supplies the test and `any` reduces the results.

Use `synthesis_intent` for input and output types, `synthesis_states` for evaluated flow states and `synthesis_derivation` for recorded expression steps. In this run 507 of 542 requests exposed word records. Of these 470 contained an unknown, 127 contained an unbound word, and 84 had a recorded expression path. Two word scans were truncated. A missing review provides no word-level evidence. The check is diagnostic. It does not veto an answer or add a task-specific rule.

## CPU and accuracy before the phrase diagnostic

The [paired timing](../benchmarks/construction/paired-cost.json) alternated the two engines on each prompt for two sweeps. Mean process CPU time per complete request with up to eight review passes and a beam of four was as follows.

| Prompts | Before | After | Speedup |
| --- | ---: | ---: | ---: |
| HumanEval | 33.17 ms | 17.12 ms | 1.94× |
| Raw MBPP | 5.03 ms | 4.07 ms | 1.23× |
| All 542 | 13.54 ms | 8.02 ms | 1.69× |

The default configuration improved from 13.39 to 8.07 ms combined. [Four further sweeps](../benchmarks/construction/final-cost.json) alternating whole engines measured 15.90 to 9.25 ms with review. Shared CPU performance fluctuated. The per-prompt pairing reduces drift. Both methods used one logical CPU on an AMD EPYC 9V74 with Python 3.12.14. We warmed shared caches once per suite, started a fresh session per request and verified every answer against its frozen hash. Timing includes vocabulary and trace construction and excludes imports, reading datasets and grading.

The [frozen comparison](../benchmarks/construction/results.json) uses EvalPlus 0.3.1, HumanEval+ v0.1.10 and raw MBPP+ v0.2.0. All four engines produced identical replies, including abstentions. One grade per unique task and solution was shared across matching arms. HumanEval was graded on the candidate submissions. MBPP pooled the first three arms. The final diagnostic refinement was compared byte for byte with those submissions before reusing the grades.

| Dataset | Submitted | Base passed | Extended passed |
| --- | ---: | ---: | ---: |
| HumanEval | 124/164 | 93/164 | 87/164 |
| MBPP | 173/378 | 120/378 | 93/378 |

The [prior evaluation](semantic-obligations.md) reported 94 MBPP+ passes. Only `Mbpp/589` changed from pass to fail on extended tests with the same program hash, grader image and dataset. The cause remains undetermined. No paired gain or loss occurred. These are development benchmarks and earlier failures influenced the architecture.

## During construction

1. Reject incompatible closed results after the first observation. Start a subsequent use of that operator on its last counterexample. Check every remaining example before accepting a match.
2. Check required argument use on closed single results, and skip deep composition when a verified flow takes precedence. Intermediate expressions and tuple components may supply partial results.
3. Group equivalent sequence views as each layer is built. Use the typed representation of the complete observation vector and keep the best representative. Two expressions that agree on those inputs can diverge elsewhere.
4. Reconsider reserve branches against an optimistic score bound within the existing search budget. Out of 7,757 reserved entries, 7,693 reopened. Only 64 were excluded by the bound. It covers the current scoring function for single results.

Across the recorded searches Cawl grouped 33,535 intermediate views and rejected 7,455 closed expressions missing an argument. The changes also reuse typed operator choices and avoid duplicate parsing of headerless requests. The measured time covers all changes together. It cannot attribute the speedup to a single check.

## Reproduce

Use the [pinned data and grading environment](semantic-goals.md#reproduce-the-study). Place the HumanEval+ release in `$OUT/official.jsonl` and the MBPP public projection and release in `$OUT/mbpp/public.jsonl` and `$OUT/mbpp/official.jsonl`. Start in the repository root. Substitute an available CPU number for 4.

```bash
set -eu
export OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=0
git worktree add --detach "$OUT/baseline-engine" 6195fc0
git worktree add --detach "$OUT/gates-engine" 5703a95
git worktree add --detach "$OUT/candidate-engine" 8a78428
git worktree add --detach "$OUT/final-engine" c926cb6
for arm in baseline gates candidate final; do
  for suite in he mbpp; do
    "$PY" -B tools/construction_trial.py "$OUT" --generate "$suite" "$arm"
  done
done
python3 -BS tools/construction_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/construction_trial.py "$OUT" --grade-mbpp
taskset -c 4 "$PY" -B tools/construction_cost.py "$OUT" > "$OUT/final-cost.json"
taskset -c 4 "$PY" -B tools/construction_cost.py "$OUT" --paired > "$OUT/paired-cost.json"
python3 -BS tools/construction_trial.py "$OUT" > "$OUT/results.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests -v
```

The archived evidence includes `previous-mbpp-grades.json` from the preceding study. The report compares it when present. A clean run without that file skips only the historical verdict comparison.
