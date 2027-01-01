# Cited Wikipedia answers

The optional `wiki` request searches a local copy of [Simple English Wikipedia from 1 November 2023](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.simple). The index covers all 241,787 articles in that snapshot, split into 695,646 passages. The tested SQLite build occupies 541,491,200 bytes. It can miss technical subjects, current events and details available only in other language editions.

## Try it

Use Python 3.12 with SQLite FTS5. The live workspace already contains `data/wiki.db`. In a fresh checkout, extract the index archive at the project root or build it once from the checksum-pinned Parquet file.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install pyarrow==27.0.0
.venv/bin/python tools/wiki_index.py --download
```

The [builder](../tools/wiki_index.py) refuses to overwrite an existing index. A custom `--output` path is for staging a build. Put the resulting database in `data/wiki.db` for inference. The existing [optional library](resources.md) combines shorter Wikipedia leads and WordNet for chat and other features. This full-passage index works independently. Ordinary chat behavior stays unchanged.

Run `python3 -BS src/solve.py` and send each line in order. Inference needs only the Python standard library, SQLite FTS5 and the local database. No network request or model download occurs at question time.

```jsonl
{"wiki":{"question":"Who wrote Pride and Prejudice?"}}
{"text":"Select title in wiki_evidence where rank = 1"}
{"text":"Select candidate in wiki_evidence where rank = 1"}
{"world":{"collection":"wiki_evidence"}}
```

Cawl answered **Jane Austen**. Its trace classified the question as a person lookup and retrieved the title *Pride and Prejudice*. The [article](https://simple.wikipedia.org/wiki/Pride%20and%20Prejudice) states “Pride and Prejudice is a book by Jane Austen.” The `agent` heuristic favored the name after “by”. The answer begins at character offset 33 of passage 0. The two follow-up queries returned `["Pride and Prejudice"]` and `["Jane Austen"]`.

## What the trace establishes

1. The [retriever](../src/wiki.py) tokenizes up to 512 characters of question text. It checks mentioned article titles and runs bounded SQLite FTS5 queries using BM25, a text relevance score. The trace records the search terms, question type, titles and query strings.
2. The reader proposes contiguous spans for names, places, dates and quantities. It scores terms in the passage and sentence, article title matches and clues such as “born in”. The scores rank candidates and have no probability interpretation.
3. The current session stores up to five reranked passages in the `wiki_evidence` table. Each row includes the source URL, article ID, passage number, candidate, character offset, heuristic and score. The shared query engine finds the maximum score and selects its candidate. Ties use retrieval order. If there is no candidate with positive score, the answer is null.
4. A new lookup replaces that evidence, including when no passages matched. Other world observations survive. A missing index or a conflicting user table causes a validation error before the session changes. Reset clears the session's observations.

Source attribution makes the extraction auditable. A copied name or date can still be the wrong answer. The system does not resolve all pronouns, verify article claims or reconcile conflicting dates.

## Benchmark results

| Full split | Questions | Unindexed chat exact | Top title exact | Indexed exact | Passage hit at five | Median request |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| NQ-Open validation | 3,610 | 0 | 79 | 151 (4.18%) | 992 (27.48%) | 37.1 ms |
| WebQuestions test | 2,032 | 0 | 62 | 100 (4.92%) | 857 (42.18%) | 30.0 ms |

The index improved exact match on both splits. **Most predictions were wrong.** The reader proposed 5,546 spans and abstained 96 times. It often retrieved text containing a reference but chose a different name or date. That gap makes evidence selection and abstention important targets for further work. Average token F1 was 6.14% on NQ-Open and 7.98% on WebQuestions. Single-answer set F1 on WebQuestions was 4.21%.

We checked all 5,546 answer spans and all 24,779 passage citations against the local database, covering 19,441 distinct passages. This verifies provenance. See [machine-readable results](../benchmarks/wiki-results.json) for latency distributions, dataset revisions, paired outcomes and checksums.

## Benchmark protocol

We ran every question from [NQ-Open validation](https://huggingface.co/datasets/google-research-datasets/nq_open/tree/5dd9790a83002ad084ddeb7c420dc716852c6f28/nq_open) and [WebQuestions test](https://huggingface.co/datasets/stanfordnlp/web_questions/tree/0e473cbe21d1e91ec18da343644498be6a3f5454/data). The [runner](../tools/benchmark_wiki.py) reads only the question column during prediction. Each question starts a fresh session. The Wikipedia index is independent of both benchmark files. The baseline used the ordinary `text` request without the optional library. The new system uses the explicit `wiki` request. That comparison measures the combined change in retrieval and answer extraction. The article-title baseline uses the title of the highest ranked evidence row from the same system.

The predictions were saved before scoring. The [verifier](../tools/verify_wiki.py) checks each selected span and passage against the database independently of benchmark labels. Use a fresh output directory on each run.

```sh
.venv/bin/python tools/benchmark_wiki.py download
.venv/bin/python tools/benchmark_wiki.py chat
.venv/bin/python tools/benchmark_wiki.py wiki
.venv/bin/python tools/verify_wiki.py data/wiki-run
.venv/bin/python tools/benchmark_wiki.py score
```

### Scoring

* **Exact match** credits a normalized answer matching any listed reference. Normalization lowercases, strips ASCII punctuation, removes English articles and collapses whitespace. All abstentions stay in the denominator.
* **Token F1** is the maximum token-overlap F1 against any reference, averaged over all questions. WebQuestions can require multiple answers. For that set we additionally report F1 between Cawl's singleton answer and the deduplicated reference set. These are local metrics, unsuitable for direct comparison with official WebQuestions leaderboard scores.
* **Passage hit at five** counts questions where any normalized reference occurs as a whole token sequence in the title or body of a returned passage. This can count incidental mentions. It is neither a proof that the passage answers the question nor a correctness score.
* **Timing** covers each request, including opening the database, retrieval, extraction and staging evidence. It excludes session creation, building the index, loading the benchmark and writing results. Other jobs shared the CPU.

## Source credits

Simple English Wikipedia contributors supply the article text. The [Wikimedia dataset card](https://huggingface.co/datasets/wikimedia/wikipedia/blob/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/README.md) lists [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). See also the [Wikimedia terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use) and [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Derived Wikipedia text in the supplied data archives is shared under CC BY-SA 4.0. Article URLs link to page histories with author credits. The index splits text and normalizes whitespace. Source pages may have changed since 2023.

The [NQ-Open card](https://huggingface.co/datasets/google-research-datasets/nq_open) lists CC BY-SA 3.0. The [WebQuestions card](https://huggingface.co/datasets/stanfordnlp/web_questions) lists its license as unknown. The downloadable evidence omits the datasets' questions and answer labels. It includes per-question hashes for matching locally downloaded data.
