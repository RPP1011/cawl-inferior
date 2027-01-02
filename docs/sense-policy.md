# Learning which WordNet readings to trust

[First run](../benchmarks/sense-policy/report.json) · [After an extra contrast](../benchmarks/sense-policy/followup.json) · [36 questions and expected answers](../benchmarks/sense-policy/probes.json)

RuleLab now learns three decisions in the [category reader](../src/rulelab/language/categories.py). It learns how far to follow a secondary noun sense, which category sense to accept when several match, and when definition overlap makes exclusion uncertain. This trial covers noun categories in scoped inventories. Other readers retain their existing policies.

The learned policy reproduced every answer from the [previous WordNet trial](wordnet-rules.md). This demonstrates that these decisions can be learned from examples selected to express the old policy. It provides no evidence of improved accuracy.

| Measure | Handwritten | Learned | Extra contrast |
|---|---:|---:|---:|
| BBH correct | 4,358 / 6,511 | 4,358 | 4,358 |
| BBH incorrect | 64 | 64 | 64 |
| BBH abstentions | 2,089 | 2,089 | 2,089 |
| Previous WordNet probes | 23 / 25 | 23 | 23 |
| Fresh questions | 27 / 36 | 27 | 27 |

The first engine was frozen before the fresh questions were written. The questions were committed before scoring. They use new sentences and include familiar vocabulary. BBH is a development benchmark. The extra contrast followed a sensitivity check and reused the same evaluation sets.

## From contrasts to an executable rule

The [lessons](../src/rulelab/relational/sense_lessons.json) contain human judgments alongside numeric observations from WordNet. Each selection example specifies a noun, a category, the desired category sense rank or null for abstention, and candidate triples. The triples hold source rank, category rank and distance. The number of competing category senses supplies a fourth input. An exclusion example records both vocabulary sizes in senses and whether a noun sense occurs in both definitions. The [index test](../tests/test_sense_policy.py) regenerates the observations from WordNet. Only numeric features enter the learned predicates.

The [predicate search](../src/rulelab/relational/predicates.py) constructs typed Flow expressions using observed integer thresholds. It permits at most three clauses, with up to two comparisons in each. RuleLab's existing induction machinery requires a unique shortest consistent expression. Five separate checks can veto the selections. Missing or contradictory evidence cannot trigger the old policy. The [binding code](../src/rulelab/relational/senses.py) stores candidate observations and learned expressions in the same temporary world records the quantity plan reads.

The resulting predicate admits a secondary source sense up to three links away. Multiple matching category senses require a jointly first-ranked reading. The exclusion predicate permits exclusion only without a shared noun in the definitions. The distance, rank and overlap tests are absent from the runtime category reader. The reader shrank by 10 lines. The reusable predicate learner and sense binding added 137 Python lines, for a net increase of 127 production Python lines. The feature definitions, WordNet traversal, best witness per target, search limits and requirement for a unique coherent result remain handwritten.

## Can the examples change behavior?

With the library fixed, changing the labels for mouse/artifact, boxer/animal, file/group and palm/plant moved the distance cutoff from three to four. On “I see two seals. How many mammals do I see?” the original rule abstained and the altered rule returned 2. This is a sensitivity test. Neither evaluated engine used the altered labels.

Withholding all chicken lessons originally left two equally short explanations. The first run recovered 26 of 28 selection pairs, with two unresolved. Adding one independent trout/fish example supplied another contrast between food and animal senses. Withholding each noun in turn now recovers 29/29 selection pairs and 12/12 exclusions. Withholding each target category in turn gives the same totals. In each selection test 19 pairs had entirely unseen numeric inputs. These are checks against the authored labels. They measure dependence on particular lessons.

## Where ambiguity still fails

All three runs passed 7/10 category questions, 6/6 perspective questions, 5/6 qualified nouns, 3/8 intentionally ambiguous questions and 6/6 incomplete reports. The 27 passes include nine expected abstentions. Four answerable questions went unanswered, and five ambiguous ones received a definite count.

For “I see two kiwis. How many birds do I see?” the observation is `[4, 1, 2, 1]`. The fourth sense reaches bird through ratite in two steps. For “How many fruits do I see?” it becomes `[3, 1, 2, 1]`. The third sense reaches fruit through edible fruit. Both receive 2. Under the conservative scoring convention the observer has not specified which kind of kiwi was seen. The reader counts only senses with a path to the requested category, so each question appears to have one interpretation. A future experiment should preserve incompatible readings through the same world query and test whether context resolves them.

## Replay

Use the same upgraded library and other [local resources](language-recovery.md) in each worktree. Run from the latest checkout. Set `INPUT` to the directory containing `bbh/` and `OUT` to an empty directory.

```sh
set -eu
export PYTHONPATH='' PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/baseline" 0b4fd50
git worktree add --detach "$OUT/initial" baee63f
git worktree add --detach "$OUT/final" 65d4e61
# Provide identical local resources to all three engines before replay.
for engine in initial final
do
    folder="$OUT/$engine-results"
    mkdir -p "$folder"
    for arm in before learned
    do
        root="$OUT/baseline"
        flag=''
        if [ "$arm" = learned ]; then
            root="$OUT/$engine"
            flag='--intervene'
        fi
        python3 -BS tools/coverage_trial.py "$root" "$INPUT" > "$folder/$arm-full.json"
        python3 -BS tools/coverage_trial.py "$root" "$INPUT" --remaining > "$folder/$arm-remaining.json"
        python3 -BS tools/sense_policy_trial.py "$root" $flag > "$folder/$arm-fresh.json"
    done
    python3 -BS tools/sense_policy_trial.py "$folder" --report > "$folder/report.json"
    python3 -BS tools/wordnet_trial.py "$OUT/$engine" "$INPUT" > "$folder/wordnet.json"
done
cmp "$OUT/initial-results/report.json" benchmarks/sense-policy/report.json
cmp "$OUT/final-results/report.json" benchmarks/sense-policy/followup.json
```
