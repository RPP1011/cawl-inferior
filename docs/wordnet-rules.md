# How WordNet interacts with RuleLab

[Paired measurements](../benchmarks/wordnet-rules/report.json) · [25 probes](../benchmarks/wordnet-rules/probes.json) · [Library setup](resources.md)

WordNet provides candidate meanings. RuleLab decides what can be done with them. For program synthesis, the [existing lexical binder](../src/rulelab/relational/lexical.py) can link a synonym to a known operation or compile a definition that the grammar can fully read. Knowing a word still does not guarantee an executable operation.

The library now retains 125,695 links between senses from WordNet 3.0. These include 89,089 kind links, 8,577 instances, 21,386 adjective similarities and 6,643 topic links. Only pointers between whole senses qualify. Topic links are indexed for inspection and unused by these readers.

## Two traces

* **“Mira believes I see three swans. I see seven ducks. How many birds does Mira believe I see?”** Learned roles bind the observer to the speaker and the believer to Mira. The matching report supplies three swans. WordNet gives the path `swan → aquatic bird → bird`. The ordinary record plan filters the temporary perspective rows and sums quantity, giving **3**. Asking what I see directly gives **7**. No inferred membership is written to the session.
* **“Smallish antique compass” or “antique smallish compass”?** The adjective link `smallish → small` supplies a known size exemplar. The seed vocabulary labels *antique* as age. Four [demonstrations](../src/rulelab/language/modifiers.json) give a unique class order, with size before age. Flow tests both permutations and selects **smallish antique compass**. The [synthetic dictionary test](../tests/test_dictionary.py) holds its adjective link fixed, swaps the relevant demonstrations and verifies that the selected order reverses.

The [unit demonstrations](../src/rulelab/language/units.json) teach the existing rewrite learner which arguments to retain. For example, “four sheets of copper” yields quantity four and referent copper. The category plan still needs evidence connecting copper to the requested category. A box of unknown contents does not license a count of the contents.

The lexicon seeds, graph search, sense preferences and abstention policy are implemented by hand. Category paths are bounded to 24 edges. Secondary senses require a path of at most three edges. If several target senses match, the reader requires a jointly primary match. A missing path can still be a false negative. The final version checks for a shared noun sense in the definitions before excluding an item from an inferred category count. Overlap can block an exclusion but cannot establish membership. This check can be too broad.

## BBH development results

| Engine | Correct / 6,511 | Wrong | Abstain |
|---|---:|---:|---:|
| Before, `5b580a2` | 4,203 | 64 | 2,244 |
| Initial links and grammar, `88abd8e` | 4,370 | 94 | 2,047 |
| After inspecting failures, `4a76df0` | 4,358 | 64 | 2,089 |

All 155 final answer changes from baseline were abstentions that became correct. The archived 276-item sample stayed at 192 correct. The previous 36 probes stayed at 35 correct. These are development measurements. The affected BBH families were inspected during development and the last change followed error analysis.

All 30 additional errors in the first run involved garlic. WordNet places one sense under flavoring and another under plants. The benchmark counted it as a vegetable. The final check withheld these answers and also withheld 12 correct initial answers. It contains no special case for any ingredient. The two final probe misses illustrate the remaining limits. “Pieces of furniture” failed to bind, and overlap on “fruit” blocked the exclusion of pears from a count of vegetables.

| Final configuration | Object counting / 250 | Adjective order / 250 | Probes / 25 |
|---|---:|---:|---:|
| All enabled | 177 | 225 | 23 |
| New links disabled, older definitions retained | 56 | 191 | 7 |
| Unit rewrite programs cleared | 159 | 225 | 20 |
| Ordering demonstrations removed | 177 | 0 | 19 |

Disabling order examples underdetermines the precedence graph. The reader abstains on all 250. The focused enabled run matched the full replay item by item. The probes were written after freezing the initial engine. The initial and final engines both passed 23, with different misses. Six expected abstentions are included in each score. All option reversals were stable. These are small authored checks, and the final replay reused them.

## Reproduce

Use the [full replay resources](language-recovery.md) in each clean worktree. The baseline uses the earlier library. Provide the upgraded copy of the same library to both other worktrees. Set `INPUT` to the directory containing `bbh/` and `OUT` to a fresh directory.

```sh
set -eu
export PYTHONPATH='' PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
git worktree add --detach "$OUT/before" 5b580a2
git worktree add --detach "$OUT/current" 88abd8e
git worktree add --detach "$OUT/guarded" 4a76df0
# Provide the local resources before running the trials.
for arm in before current guarded
do
    python3 -BS tools/coverage_trial.py "$OUT/$arm" "$INPUT" > "$OUT/$arm-full.json"
    python3 -BS tools/coverage_trial.py "$OUT/$arm" "$INPUT" --remaining > "$OUT/$arm-remaining.json"
done
python3 -BS tools/wordnet_trial.py "$OUT/current" "$INPUT" > "$OUT/ablation.json"
python3 -BS tools/wordnet_trial.py "$OUT/guarded" "$INPUT" > "$OUT/guarded-ablation.json"
python3 -BS tools/wordnet_report.py "$OUT" > "$OUT/report.json"
cmp "$OUT/report.json" benchmarks/wordnet-rules/report.json
```

The runner serializes numeric answers as strings for the repository grader and retains the original values in the trial records.
