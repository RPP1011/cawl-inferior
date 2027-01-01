# Wikipedia facts in the shared world

Cawl keeps two independent, optional local indexes from the same November 2023 Simple English Wikipedia snapshot.

* The [passage index](wikipedia.md) searches text for the `wiki` Q&A endpoint. It puts up to five scored passages in `wiki_evidence`. The published NQ-Open and WebQuestions results measure this path.
* The [fact builder](../tools/build_wiki_facts.py) scans the first passage of each article for dates and a small set of explicit relationships. It writes a persistent SQLite database. A `knowledge` request follows a path through those facts, loading the matching rows into `wiki_facts`. We tested this extension separately after freezing the passage predictor.

## Inspect a two-hop answer

With `data/wiki-facts.db` installed, start `python3 -BS src/solve.py`. Each request below is a single JSON line.

```jsonl
{"world":{"knowledge":{"subject":"Pride and Prejudice","path":["written_by","born_on"]},"question":"Select value in wiki_facts where hop = 2"}}
{"world":{"collection":"wiki_facts"}}
{"world":{"knowledge":{"subject":"France","path":["^capital_of"]},"question":"Select value in wiki_facts"}}
```

The first query returns `["16 December 1775"]`. The next request shows its two supporting claims.

| Hop | Subject | Relation | Object | Source |
|---:|---|---|---|---|
| 1 | Pride and Prejudice | `written_by` | Jane Austen | [Book article](https://simple.wikipedia.org/wiki/Pride_and_Prejudice) |
| 2 | Jane Austen | `born_on` | 16 December 1775 | [Author article](https://simple.wikipedia.org/wiki/Jane_Austen) |

Each row includes the lead passage, article ID, URL and supporting path. The third request traverses `capital_of` in reverse and returns `["Paris"]`. A new knowledge lookup replaces the active fact rows. Other world tables stay available. Clearing a session leaves the on-disk indexes intact.

A small grammar also translates some questions into the same paths. The request `{"wiki":{"fact":"What year was the author of Pride and Prejudice born?"}}` returns `1775` and the two links used to derive it. It abstains when the final step lacks a unique value. The separate `{"wiki":{"question":"..."}}` interface searches passages.

Use an exact article title. Omit `path` to read the subject's outgoing claims. A path can contain up to four relation names. Prefix a relation with `^` to reverse it. The `value` column holds the endpoint of each step. Select the final hop explicitly because an incomplete path can still have evidence from earlier steps. Missing evidence is inconclusive. A query with over 64 rows fails instead of silently dropping candidates.

## Scope and limitations

The builder examined 241,787 article leads and produced 31,238 claims about 20,170 distinct subjects.

| Relation | Claims |
|---|---:|
| `born_on` | 19,773 |
| `died_on` | 11,068 |
| `written_by` | 194 |
| `capital_of` | 153 |
| `country_in` | 50 |

Date rules validate day, month and year and reject reversed lifespans. Entity links require an exact title match. These narrow patterns miss paraphrases and alternate names. A matching sentence can still refer to the wrong subject or contain an inaccurate or outdated statement. Inspect the cited text. The figures describe coverage. No large-scale factual accuracy audit was conducted.

To rebuild from `data/wiki.db`, run `python3 -BS tools/build_wiki_facts.py` with a new output path or before installing the facts archive. The extracted claims are usable independently once built. The [tests](../tests/test_world_knowledge.py) use a small synthetic encyclopedia.

## Does the fact index improve open-domain Q&A?

It made no measurable difference on these questions. We froze the fact grammar, generated answers from the question column alone, then compared them with the existing [passage benchmark](wikipedia.md) using the same scoring function. This is a follow-up on already evaluated splits. The facts-first column uses the frozen passage prediction wherever the fact path abstained.

| Dataset | Questions | Parsed paths | Fact answers | Fact exact | Passage exact | Facts-first exact |
|---|---:|---:|---:|---:|---:|---:|
| NQ-Open validation | 3,610 | 71 | 0 | 0 | 151 | 151 |
| WebQuestions test | 2,032 | 15 | 1 | 0 | 100 | 100 |

Only 86 questions fit the grammar. Only one had a unique endpoint in the index and its answer did not match the references. The book example demonstrates a working query path. It says little about coverage on natural questions.

After completing the passage benchmark, run the following commands in the same environment using its data and prediction directories. The [results](../benchmarks/wiki-fact-results.json) also show token F1.

```sh
.venv/bin/python tools/score_wiki_facts.py predict
.venv/bin/python tools/score_wiki_facts.py score
```

## Attribution

The fact database contains excerpts from the 1 November 2023 [Simple English Wikipedia snapshot](https://huggingface.co/datasets/wikimedia/wikipedia/tree/b04c8d1ceb2f5cd4588862100d08de323dccfbaa/20231101.simple). Article text is by Wikipedia contributors. Each row includes its page URL, where the history lists contributors. The builder normalizes whitespace, selects lead passages and extracts relations. Derived Wikipedia content is shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). See the [source and license notes](wikipedia.md#source-credits).
