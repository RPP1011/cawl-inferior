# Recovering lost BBH capabilities through RuleLab

[All 61 losses](../benchmarks/language-recovery/losses.csv) · [Paired results](../benchmarks/language-recovery/report.json) · [New probes](../benchmarks/language-recovery/probes.json) · [Tests](../tests/test_language_coverage.py)

We replayed four revisions with the same optional library and public BBH inputs. The full score pools all examples, counting abstentions as incorrect. Task sizes vary.

| Revision | Archived 276 | Remaining 6,235 | Correct out of 6,511 | Wrong | Abstained |
|---|---:|---:|---:|---:|---:|
| Earlier solvers, `8ceddcf` | 198 | 4,792 | 4,990 (76.6%) | 1,169 | 352 |
| Previous RuleLab, `19edd9a` | 138 | 3,115 | 3,253 (50.0%) | 2 | 3,256 |
| First freeze, `19d7fa8` | 192 | 3,761 | 3,953 (60.7%) | 64 | 2,494 |
| After delimiter work, `15d4110` | 192 | 4,011 | 4,203 (64.6%) | 64 | 2,244 |

The final version retained every correct answer from `19edd9a`. It answered another 950 correctly and 62 incorrectly. Among the answers it gave, 4,203/4,267 were correct (98.5%). The earlier solver version still leads by 787 correct answers overall. Its corresponding precision was 4,990/6,159 (81.0%).

## What accounted for the 61?

The original [strict replay](language-derivations.md) fell from 198 to 137. A later perspective change raised that to 138 by solving a different item. This work recovered 38 of the 61, plus 16 other successes on the archived sample. The resulting 192 includes seven lexical substitutions. Excluding all seven wordplay successes leaves 185.

| Family | Lost | Recovered | Evidence or remaining gap |
|---|---:|---:|---|
| SVG geometry | 10 | 10 | Connected vertices, side counts, distances and arc constraints |
| Modifier order | 9 | 9 | Class precedence induced from ordered examples, competing senses |
| Formal validity | 5 | 5 | Counterexample search over unary property assignments |
| Calendar arithmetic | 4 | 4 | Relative offsets from explicit dates |
| Pronoun reference | 2 | 2 | Competing participants in restricted clause forms |
| Translation changes | 2 | 2 | Aligned names and numbers |
| Wordplay | 9 | 6 | A unique change of a dictionary lemma sharing a part of speech |
| Movie comparison | 6 | 0 | Missing article evidence for at least one title per lost example |
| Sports | 7 | 0 | Missing biography or activity domain |
| Sarcasm | 4 | 0 | No grounded contrast between intent and context |
| Causal judgment | 3 | 0 | No supported causal interpretation of these narratives |

The old engine used a polarity fallback on all seven sports successes and all three causal successes. Nine other successes changed their selected content when we reversed option order, including all four sarcasm answers. Stability alone does not establish reasoning. The final engine retained the same selected content on all 144 answered multiple-choice items in the archived sample.

## Inside RuleLab

The language [compiler](../src/rulelab/language/expressions.py) recognizes additional English constructions. Readings use the existing [temporary world table and typed Flow evaluator](../src/rulelab/language/derivation.py). The verifier rebinds each request and replays its answer and evidence. No benchmark IDs or gold targets enter the readers. The implementation includes substantial hand-written syntax, vocabulary and semantic constraints. Only some relationships are learned.

* [Ordering](../src/rulelab/language/ordering.py) uses four [example sequences and lexical classes](../src/rulelab/language/modifiers.json) to constrain the order. For “good pyramidal grey Indian cloth computer” the first option maps to ranks 0, 3, 4, 5, 6. The alternative maps to 0, 3, 6, 5, 4. Flow checks whether sorting preserves each sequence, yielding `[true, false]`. “Silver” may have two readings. Multiple supported options cause abstention.
* [Paths](../src/rulelab/language/paths.py) cover a subset of absolute SVG commands and tolerate coordinate rounding. All 23 geometry mismatches outside the archived sample were rectangle predictions with trapezoid targets. Some inputs admit both labels under an inclusive definition. We kept the benchmark labels and counted all mismatches.
* [Calendar](../src/rulelab/language/calendar_dates.py) uses day or week offsets. [Implication](../src/rulelab/language/implication.py) checks at most nine properties for universal rules or one individual. Unsupported quantifiers cause abstention.
* [References](../src/rulelab/language/references.py) narrows candidate antecedents in a few grammatical frames. [Alignment](../src/rulelab/language/contrasts.py) tests numeric differences and single-character substitutions in names anchored by shared capitalized words. Both are limited heuristics.
* [Lexical contrast](../src/rulelab/language/contrasts.py) is a proxy for wordplay. Dictionary evidence cannot establish humor. [Feature comparisons](../src/rulelab/language/features.py) require evidence for both sides. Word overlap is a limited model of similarity. A shared activity domain cannot establish that an event actually happened.
* Delimiter completion uses a Flow rolling record to track position, pending closers and validity. A mismatched prefix stays invalid even if subsequent characters balance the counts. The same record supports yes/no balance checks.

## Transfer and limitations

The 276 examples were development data. We read the misses before implementation. After freezing at `19d7fa8`, we wrote 36 more hand-authored questions. The engine answered 21 of 22 answerable probes correctly, abstained on the remaining one and passed all 14 required abstentions. The previous engine abstained on all 36. The miss changes “Carlos” to “Carla”, outside the equal-length substitution model. This small test uses familiar constructions.

We then evaluated the 6,235 items outside the archived sample. This is a disjoint replay, with no guarantee of historical blindness. The first freeze gained 646 correct answers on these items. That replay exposed the 250 delimiter questions, absent from the archived sample. Adding delimiter handling after inspection changed exactly those 250 outcomes and solved all of them. The final 64.6% is a development result.

The bAbI sample stayed at 320/320. The perspective suites scored 29/33, 39/43 and 38/41. All 494 repository tests passed with the full test settings.

## Reproduce

Use the input layout and optional resources in [the original replay](headline-rerun.md). Provide the same local library, semantic store, science index and vendor resources in each checkout. A dictionary-only profile cannot reproduce the reference comparisons. Set `INPUT` to the directory containing `bbh/` and `babi.tar.gz`, and `OUT` to a fresh directory.

```sh
set -eu
export PYTHONPATH='' PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/old" 8ceddcf
git worktree add --detach "$OUT/before" 19edd9a
git worktree add --detach "$OUT/current" 19d7fa8
git worktree add --detach "$OUT/final" 15d4110
# Provide the optional resources in each worktree before proceeding.
for arm in old before current final
do
    python3 -BS tools/coverage_trial.py "$OUT/$arm" "$INPUT" --proofs "$OUT/$arm-proofs.json" > "$OUT/$arm-full.json"
    python3 -BS tools/coverage_trial.py "$OUT/$arm" "$INPUT" --remaining > "$OUT/$arm-remaining.json"
done
python3 -BS tools/coverage_report.py "$OUT" "$OUT/check"
cmp "$OUT/check/report.json" benchmarks/language-recovery/report.json
cmp "$OUT/check/losses.csv" benchmarks/language-recovery/losses.csv
```

[The runner](../tools/coverage_trial.py) uses the repository's grader. Numeric replies are serialized as text at the grader boundary because the archived normalizer expects strings. Raw records preserve the original values. The [report generator](../tools/coverage_report.py) verifies historical item sets, compares paired outcomes and separates the post-inspection result.
