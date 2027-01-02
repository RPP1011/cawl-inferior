# Optional resources

The offline [demo](../demo.py) needs only Python. These optional builds reproduce the research setup. Run from the repository root on macOS or Linux. Keep source archives in `data/` and build in a fresh checkout. The scripts verify SHA-256 digests before reading inputs. Rebuilding replaces locally generated files in `src/kb/` and `src/concepts/store/`.

| Local file | Source | Used for |
|---|---|---|
| `simple.parquet` | [Simple English Wikipedia, November 2023](https://huggingface.co/datasets/wikimedia/wikipedia/blob/main/20231101.simple/train-00000-of-00001.parquet) | Reference text and article leads |
| `wordnet.zip` | [WordNet 3.0 via NLTK](https://github.com/nltk/nltk_data/blob/gh-pages/packages/corpora/wordnet.zip) · [Princeton license](https://wordnet.princeton.edu/license-and-commercial-use) | Definitions |
| `captions.zip` | [Karpathy caption splits](https://cs.stanford.edu/people/karpathy/deepimagesent/caption_datasets.zip) | COCO training descriptions only |
| `ARC.zip` | [AI2 ARC V1, February 2018](https://ai2-public-datasets.s3.amazonaws.com/arc/ARC-V1-Feb2018.zip) | Background sentences only |

## Build and audit the English dictionary

For vocabulary inspection alone, put the pinned `wordnet.zip` in `data/` and run the following from a fresh checkout with Python 3.11 or later and SQLite FTS5.

```sh
python3 tools/resources.py dictionary
python3 tools/dictionary_audit.py data/wordnet.zip
```

Both build profiles use the same `src/kb/library.db`. The dictionary profile refuses to overwrite an existing database. Fresh builds include the WordNet sense links. To add them to an existing local dictionary or combined index that has the wordnet table, run `python3 tools/resources.py relations data` with the pinned archive in `data/`. This preserves Wikipedia and checks the sense IDs. It rejects symlinks and already upgraded databases. For older libraries without a sense index, use the full library profile below. Restart Cawl after installing a database. The [audit and paired trial](typed-binding.md) explain which terms are defined, which phrases have learned operations and how to query the evidence.

## Build the library

Use a Python environment with DuckDB installed and SQLite compiled with FTS5. Run this step before building semantic tables.

```sh
python3 -m pip install duckdb
python3 tools/resources.py library
```

The full build contains 241,787 Wikipedia excerpts and 206,941 WordNet entries. Each dictionary entry connects a headword to one sense. The original WordNet notice is stored in the database's `licenses` table.

## Learn semantic tables

A C++17 compiler is required for the article co-occurrence index. The builder reads 82,783 COCO training groups and the local library. To inspect the evidence for a pair of words, run the console from `src`.

```sh
python3 tools/resources.py semantic
(cd src && echo '{"words":["bike","bicycle"]}' | python3 -m concepts.console)
```

## Index science passages

This step is independent of the first two. The retrieval helper uses POSIX memory mapping. Reserve several GB of disk space for archives, temporary files and the resulting index.

```sh
python3 tools/resources.py science
```

## Enable original PyBot responses

The chat router can use [Hugging Face PyBot](https://github.com/huggingface/pybot/tree/7d63c7fbebb44c7e466e5c8b5c1f341ab767929e) for conversation and travel data. It is an optional external Python dependency under [Apache 2.0](https://github.com/huggingface/pybot/blob/7d63c7fbebb44c7e466e5c8b5c1f341ab767929e/LICENSE). The reference configuration uses this revision.

```sh
git clone https://github.com/huggingface/pybot.git vendor/pybot
git -C vendor/pybot checkout --detach 7d63c7fbebb44c7e466e5c8b5c1f341ab767929e
python3 src/chat.py
```

Check each source's terms before redistributing any derived resources. All four archives, generated indexes, reference tables and the external checkout stay outside version control.
