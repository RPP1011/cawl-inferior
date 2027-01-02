# Composing noun phrases before reasoning

[Paired results](../benchmarks/noun-grammar/report.json) · [Initial experiments](../benchmarks/noun-grammar/initial.json) · [First 30 probes](../benchmarks/noun-grammar/probes.json) · [16 follow-up probes](../benchmarks/noun-grammar/holdout.json)

## What changed

The [noun lessons](../src/rulelab/language/nouns.json) teach the existing RuleLab rewrite grammar which constituent carries number. The grammar learns to project the right argument in an ordinary compound and the left argument across “of”, “for” and “in”. Longer examples teach which reduction happens first. Token positions keep repeated words distinct. The [noun binder](../src/rulelab/language/nouns.py) changes only the selected constituent and keeps the complete expression.

For “two field mice and a rat”, the quantity reader supplies 2 and the surface text “field mice”. The learned projection selects “mice”. WordNet gives “mouse” and confirms “field mouse” as a unit. The world records both the surface text and the normalized item. The existing category plan counts three rodents. Substituting “computer mice” gives one rodent. “Boxes of field mice” selects “boxes” after reducing the complement. Cawl does not infer how many animals a box contains.

The same interpretation is available to dictionary spans, scoped reports, record questions, positional references and spatial inventory lookup. The legacy release files, including the original scene singularizer used by the legacy event parser, remain frozen. The optional dictionary still provides lexical evidence. Demonstrated forms and a suffix learner provide limited coverage without it.

The [reference reader](../src/rulelab/language/references.py) learns which participant positions survive a construction from [annotated examples](../src/rulelab/language/references.json). Article demonstrations and noun spans replace the fixed “the + one word” pattern. The ordinary Flow expression maps the learned positions back to names and checks the choices. The source is interpreted before the options are compared.

This is a partial migration. The lesson vocabulary and annotations are authored. Tokenization, number and color extraction, suffix voting, slot boundaries, part-of-speech checks and several input guards remain handwritten. A syntactically valid participant name does not automatically acquire a WordNet category. The existing sense-selection and exclusion policies are unchanged.

## Paired measurements

| Engine | BBH correct / 6,511 | Wrong | Abstained | First 30 | Next 16 |
|---|---:|---:|---:|---:|---:|
| Before, `30ab6d1` | 4,358 | 64 | 2,089 | 9 | 4 |
| Counted noun phrases, `65bf2c5` | 4,363 | 63 | 2,085 | 20 | 9 |
| Composed participants, `0ef101f` | 4,363 | 66 | 2,082 | 27 | 14 |

All previously correct BBH answers survived. Four colored-object questions and one object-counting question became correct. The noun-only stage corrected one wrong answer and four abstentions. The participant stage changed three abstentions to incorrect choices. Those were variants of a meeting between an educator and a student about a grading policy. Both people are grammatical candidates. Cawl selected “Ambiguous” while the benchmark expects the educator. The archived 276-item subset stayed at 192 correct.

In the first noun experiment, four correct counts became wrong because the literal WordNet headword “trumpets” denotes a plant. Using grammatical number to request attested inflections recovered all four. The first frozen reference engine scored 25/30. After inspecting two failed participant names, I allowed compatible constituent tags to form a participant span even when the entire phrase lacks an entry. This raised the reused set to 27/30. Clearing the learned head programs drops this to 9/30, and clearing the antecedent programs alone gives 20/30. The 30 include five expected abstentions. The three remaining misses involve a missing compound entry, an overly conservative exclusion and an unsupported prepositional phrase.

The second set was written and committed after the final engine freeze. It includes three expected abstentions. On question 8, the correct answer “the hotel manager” masks a partial subject reading of “airline” for “airline pilot”. Reversing the participants exposed the error in question 9. The other miss was an unsupported past-tense question. Requiring the correct answer and complete names for successful reference choices gives 13/16. Reversing option order did not change the answers. These small authored sets target the affected constructions. They are separate from BBH.

The earlier 61 WordNet and sense probes stayed at 50 correct. One abstention became an incorrect 4 because the WordNet path counts a lamp as furniture and the probe expects 3. The 128-command SCAN comparison stayed at 128/128. All 840 BFCL tool predictions were identical between the two engines.

## Replay

Use the full [local replay resources](language-recovery.md), including the upgraded WordNet index, in all worktrees. Set `INPUT` to the directory containing `bbh/` and `OUT` to a fresh directory.

```sh
set -eu
export PYTHONPATH='' PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/before" 30ab6d1
git worktree add --detach "$OUT/counted" 65bf2c5
git worktree add --detach "$OUT/composed" 0ef101f
# Supply identical local resources before running these commands.
for arm in before counted composed
do
    python3 -BS tools/coverage_trial.py "$OUT/$arm" "$INPUT" > "$OUT/$arm-full.json"
    python3 -BS tools/coverage_trial.py "$OUT/$arm" "$INPUT" --remaining > "$OUT/$arm-remaining.json"
    flag=''
    if [ "$arm" = composed ]; then flag='--ablate'; fi
    python3 -BS tools/noun_trial.py "$OUT/$arm" $flag > "$OUT/$arm-probes.json"
done
python3 -BS tools/noun_trial.py "$OUT" --report before counted composed > "$OUT/report.json"
cmp "$OUT/report.json" benchmarks/noun-grammar/report.json
```

The historical initial report covers two intermediate engines at `c7108a0` and `2e1e87a`. It predates the additional 16 questions and span audit.
