# Typed binding and English vocabulary

[Dictionary audit](../benchmarks/typed-binding/dictionary.json) · [Paired scores, expressions and remaining words](../benchmarks/typed-binding/results.json) · [Build instructions](resources.md#build-and-audit-the-english-dictionary)

This report describes the initial coverage experiment. The [follow-up trial](sense-trial.md) uses dictionary senses to propose typed interpretations and tests them against examples.

## What does it mean to know a word?

Cawl can look up **147,306 of 147,306 distinct English headwords in WordNet 3.0**. These comprise 83,118 entries without spaces and 64,188 multiword entries. The dictionary provides 206,941 links to 117,659 distinct senses. A word can have several senses, and several words can name the same sense.

A definition, a learned operation and a verified answer are different observations. For example, the dictionary supplies meanings for both words in *count inversions*. The phrase still requires a rule for comparing pairs out of order. Counting the input elements can fit a public example by accident.

Try the following in one session with the [dictionary installed](resources.md#build-and-audit-the-english-dictionary).

```jsonl
{"world":{"vocabulary":"bank, ice cream, quorp"}}
{"text":"Select definition from word_senses where term = bank"}
{"world":{"phrases":"count inversions"}}
{"world":{"collection":"word_senses"}}
```

The first response leaves `quorp` unknown and includes *ice cream* as a whole. The second returns several possible senses of *bank*, including a river bank and a financial institution. The third flags *count inversions* as unresolved. The last shows the evidence for that phrase.

- `program_unknown` preserves gaps in the program vocabulary. `dictionary_only` lists the gaps explained lexically. `unknown` lists what remains. `defined_terms` also includes dictionary matches for words already recognized by the program grammar.
- `word_senses` belongs to the last standalone inspection. `synthesis_senses` belongs to the last program review. Each row carries the surface form, lemma, part of speech, synset ID, rank within that part of speech, first token span and definition. Combine `definition` with `continuation` when present. Rank reflects dictionary order. Cawl does not automatically choose a sense.
- The [existing library](../tools/library.py) now includes all names in each synset and removes adjective usage markers from headwords. The earlier four-name limit and marker handling together missed 4,351 headwords and 8,388 headword-to-sense links. Exact matches take priority, then attested inflection exceptions, then regular suffix substitutions checked against the corresponding part of speech.
- The [audit](../tools/dictionary_audit.py) compared every indexed word and ordered sense with the pinned WordNet index, submitted each term through `Session`, and checked the entire projected definition against the stored text. No individual query lost or clipped a sense. A long request can exceed the 160-token input view or the 512-row, 64 KiB table budget. Check `truncated` and `senses_truncated`. Looking up an individual term gives its complete view.
- With no indexed library, `dictionary_available` is false and the program vocabulary remains available. The database stays outside Git. The same code supports dictionary-only and combined Wikipedia builds.

Only 105 WordNet headwords exactly match forms in the frozen Flow grammar. This overlap counts surface forms, including ambiguous words. It cannot measure the number of concepts Cawl understands. The corpus omits some common function words, specialized terms and many identifiers.

## How RuleLab uses phrases

The [binder](../src/rulelab/flow/binder.py) previously excluded 371 of the 542 prompts from Flow based on their input types. Other search rules could still solve some of those tasks. The binder now reads the grammar for all input types and checks the resulting tree against the requested output and every free input. Homogeneous arguments can feed reducers. A learned expression such as replacement can bind distinct argument slots.

The [composer](../src/rulelab/composition.py) uses observed operand types to decide when learned precedence applies. A scalar operation can be lifted over a collection. If no whole-value order produces the requested type, it can retry one explicit row projection. On two strings, *length* can ask for the outer size, while *sum of lengths* requires `sum(map(arg1, size(item)))`. A partially understood instruction with competing orders can still reach bounded discovery. Complete competing interpretations remain explicit.

[Usage demonstrations](../src/rulelab/flow/flow_lessons.json) teach phrases through the existing grammar. The candidates include primitive operations and a finite set of [reusable expression trees](../src/rulelab/flow/definitions.py) supplied by the developer. The learner checks which candidate uniquely reproduces the observations. Numeric discovery and binding share the same implementations for primality, decimal digits and perfect squares. Dictionary text supplies lexical evidence during review and has no authority to register executable operations.

## Paired results

All five revisions used the same 164 HumanEval+ and 378 raw MBPP+ prompts with a three-second inference deadline. The isolated EvalPlus 0.3.1 grader checked each distinct task and source pair once. The two dictionary runs reproduced every prediction from the phrase run byte for byte, so the same grades apply. Abstentions count as failures.

| Revision | HumanEval+ | MBPP+ | Flow matched public examples | Unknown words across reviews |
|---|---:|---:|---:|---:|
| Before | 88 | 96 | 14 | 2,108 |
| Broader binder | 88 | 97 | 40 | 2,108 |
| Expression lessons | 89 | 98 | 45 | 1,961 |
| WordNet and exceptions | 89 | 98 | 45 | 522 |
| With regular inflections | 89 | 98 | 45 | 202 |

The last column counts each spelling once per prompt across **506 recorded vocabulary reviews**. The other 36 prompts had no encoding trace. The final 202 occurrences include 65 distinct spellings from HumanEval and 51 from MBPP, with 102 distinct spellings across both. Examples include *whether*, *sublist* and *sequnece*. Thirteen reviews hit the sense table limit. The full spelling counts are in `remaining_words` in the paired report.

All previous paired passes were retained. Three predictions gained a plus pass.

| Task | Previous interpretation | New interpretation |
|---|---|---|
| HumanEval/94 | Maximize the digit sum of a prime | Select the largest prime, then sum its digits |
| Mbpp/19 | Check for a nonpositive element | Check whether the elements fail distinctness |
| Mbpp/807 | Return the first element modulo two | Return the first element that passes the odd predicate |

HumanEval/94 and Mbpp/19 were examined during development. These are regression results on known prompts. No task IDs, prompt comparisons or benchmark answers were added to inference. The prior MBPP+ report counted 95 passes. Identical source for Mbpp/589 failed the earlier plus run and passed this one. The paired change is **two**. The broader binder also abstained on Mbpp/94, where the old submission was wrong.

The final base scores were 95/164 and 125/378. No inference errors or grading timeouts occurred. All 289 submitted plans replayed against their public evidence. The existing cross-domain probes held at 75/80 table queries, 8/8 order contrasts and 17/18 layout contrasts. A measured gain in dictionary coverage alone gave no increase in program accuracy.

## Reproduce

Use the [data, PyArrow and Docker setup](rulelab-discovery.md#reproduce). Set `PY` to the Python interpreter with PyArrow, `DATA` to the absolute directory holding the pinned WordNet archive and `OUT` to a fresh absolute directory containing `official.jsonl` and `mbpp/official.jsonl`. The first three worktrees must have no optional library.

```sh
set -eu
export PYTHONPATH=tools PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
python3 -BS tools/mbpp_inputs.py project "$OUT/mbpp/official.jsonl" "$OUT/mbpp/public.jsonl"
for arm in before binder phrases dictionary refined
do
    revision=$(python3 -BS -c 'from binding_trial import REVISIONS; import sys; print(REVISIONS[sys.argv[1]])' "$arm")
    git worktree add --detach "$OUT/$arm-engine" "$revision"
    case "$arm" in
        dictionary|refined) python3 -B "$OUT/$arm-engine/tools/resources.py" dictionary "$DATA" ;;
    esac
    python3 -BS tools/binding_trial.py "$OUT" --probe "$arm"
    "$PY" -B tools/binding_trial.py "$OUT" --infer he "$arm"
    "$PY" -B tools/binding_trial.py "$OUT" --infer mbpp "$arm"
done
python3 -BS "$OUT/refined-engine/tools/dictionary_audit.py" "$DATA/wordnet.zip" > "$OUT/dictionary.json"
"$PY" -B tools/binding_trial.py "$OUT" --replay refined > "$OUT/refined-replay.json"
python3 -BS tools/binding_trial.py "$OUT" --grade-he "$OUT/official.jsonl"
python3 -BS tools/binding_trial.py "$OUT" --grade-mbpp
python3 -BS tools/binding_trial.py "$OUT" --contrasts > "$OUT/contrasts.json"
python3 -BS tools/binding_trial.py "$OUT" > "$OUT/results.json"
CAWL_DOCKER_TESTS=1 python3 -BS -m unittest discover -s tests
```
