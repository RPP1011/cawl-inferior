# Semantic reference tables

`memory.py` loads cached records from the generated `store/` directory. Inspect the builder in `tools/resources.py` and the modules it invokes before changing a table schema. Restart the process after replacing tables to clear cached lookups.

Build the library before the semantic profile. See [resource prerequisites](../../docs/resources.md) for pinned inputs, DuckDB, SQLite FTS5 and C++17. Use a fresh checkout for rebuilds because they replace generated files. With tables installed, inspect a pair from the repository root.

```sh
(cd src && echo '{"words":["bike","bicycle"]}' | python3 -m concepts.console)
```
