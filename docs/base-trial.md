# Nine benchmark families on CPU

We used the [SmolLM3 base model card](https://huggingface.co/HuggingFaceTB/SmolLM3-3B-Base#evaluation)
to identify the tasks, language set and example counts in the comparison image.
Cawl is deterministic and exposes an option ranker and a chat interface. It
does not expose token log probabilities. These are local measurements using
those native interfaces. Differences in formatting, likelihood scoring,
generation and graders prevent a controlled comparison with the published rows.

| Task | Cawl | Evaluation |
|---|---:|---|
| HellaSwag | 30.69% | 3,082 / 10,042 validation |
| ARC | 25.63% | Equal mean of Easy 644 / 2,376 and Challenge 283 / 1,172 test |
| MMLU-Pro | 15.23% | 1,832 / 12,032 test |
| BoolQ | 61.04% | 1,996 / 3,270 validation |
| MATH | 0.00% | 0 / 5,000 test with four demonstrations |
| HumanEval+ | 29.27% | 48 / 164 passed both suites with one attempt |
| Global MMLU | 26.16% | Five-language mean over 70,210 test rows |
| FLORES-200 | 14.90 chrF++ | English to five languages, 1,012 devtest sentences each |
| RULER 64K | 0.00% coverage | All 1,300 prompts hit the size limit, zero credited answers |

## What the scores show

* Questions and options went to a fresh `Session`. The scripts do not pass
  dataset identifiers or answer keys into inference. Inputs used the checkout's
  available resources. No additional search over Wikipedia, package metadata
  or benchmark solutions ran. Repeating all 99,102 multiple-choice cases with
  PyArrow 20 instead of 27 gave byte-identical prediction records.
* Uniform guessing averages 25% on HellaSwag and approximately 11.09% on
  MMLU-Pro. Both beat that baseline. ARC and Global MMLU are near 25%.
  On BoolQ always choosing yes gets 62.17%, better than Cawl. The measured
  61.04% should not be read as strong passage understanding.
* For MATH the first four training solutions precede each problem. We compare
  the normalized final answer with the last boxed reference. This is stricter
  than a symbolic equivalence grader. The long prompt triggered 4,130 requests
  for clarification. Without demonstrations, 47/5,000 matched (0.94%).
  That additional diagnostic includes 58 errors counted as misses. All 5,000
  answer keys parsed. The extra run does not replace the four-shot result.
* For HumanEval+ we generated one reply per prompt, then ran the packaged
  EvalPlus test functions and original HumanEval tests in a network-disabled,
  read-only Docker container. We checked for a top-level function with the
  requested entry point. Every candidate that had one ran in a fresh process
  with a five-second alarm per suite. Of 164 responses, 66 lacked that
  function. Of the other 98, the stronger tests gave 48 passes, 41 incorrect
  outputs, eight exceptions and one timeout. All 48 passed the original tests.
  The original tests alone accepted 54. All 164 answers match the old output
  hashes. Treat this as a test-strength comparison on familiar prompts.
* Global MMLU accuracy was 25.57% French, 26.05% Spanish, 26.95% German,
  26.18% Italian and 26.06% Portuguese. Each language has 14,042 items.
* FLORES uses five development pairs, two-letter language tags, one pair per
  demonstration and only the first output line. The primary score averages
  SacreBLEU chrF++ with word order 2 across the same languages. No output
  exactly matched its reference. In 5,023 of 5,060 cases, every word on the
  first line already occurred in the prompt, counting case-insensitive word
  tokens. The score largely measures shared fragments. The summary also
  contains BLEU, the reverse direction and a two-line language-name format.
* For RULER we used a public SmolLM3-tokenized 65,536-budget set with 100
  examples per task across 13 tasks. Each full input plus answer prefix went
  to the chat interface. Prompts ranged from 126,070 to 318,212 characters.
  All exceeded the 10,000-character input limit. Counting rejections as
  misses gives zero. This cannot tell us how well the model retrieves
  information after ingesting a long context.

## Reproduce the trial

[Machine-readable scores](../benchmarks/base/summary.json) and
[snapshot URLs and digests](../benchmarks/base/datasets.json) are included.
The Cawl inference snapshot for these requests is `91238b1`. Later work
added an independent reproduction endpoint. Use the current scoring scripts.
Use a clean directory for new predictions. On Linux, install Python 3.12,
PyArrow 20.0.0 and SacreBLEU 2.5.1. Docker is only needed to test generated code.

```sh
python3 tools/base_data.py
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1
OUT=data/cpu-run
python3 -B tools/base_choices.py "$OUT/choices"
python3 -B tools/base_text.py "$OUT/text" humanevalplus ruler math math_zero
for language in fra spa deu ita por
do
  python3 -B tools/base_text.py "$OUT/text" "cf_eng_$language" "cf_${language}_eng" "flores_eng_$language"
done
```

For the grading image use a Linux amd64 host and the pinned CPython 3.13
base. The NumPy wheel used here had SHA-256
`1bc23a79bfabc5d056d106f9befb8d50c31ced2fbc70eedb8155aec74a45798f`.
The original [HumanEval archive](https://github.com/openai/human-eval/blob/master/data/HumanEval.jsonl.gz)
must be available at `data/HumanEval.jsonl.gz` for the paired check.

```sh
mkdir -p data/grader
python3 -m pip download --only-binary=:all: --python-version 3.13 --platform manylinux_2_17_x86_64 --no-deps numpy==2.2.6 -d data/grader
docker build --network none -t cawl-plus:local -f tools/evalplus.Dockerfile data/grader
python3 tools/grade_base_code.py "$OUT/text/humanevalplus.jsonl" "$OUT/grades.json"
python3 tools/grade_base_code.py "$OUT/text/humanevalplus.jsonl" "$OUT/original.json" data/HumanEval.jsonl.gz
python3 tools/score_base.py "$OUT" "$OUT/summary.json"
```

To audit the saved results, unpack the evidence archive, point `OUT` to its
root and run just the last command after downloading the public snapshots.
Wall times and individual timeouts can vary by machine.
