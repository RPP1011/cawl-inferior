# Learning relations from terminal output and Python

Cawl can build a temporary graph from text it has just observed. It extracts
a vocabulary for entities and relations in the current session. It needs no
predefined list of the operators that occur in the transcript. File selection
and repair use this evidence only when requested. The [paired trial](raw-trial.md)
found no increase in solved tasks, so discovery remains off by default.

## Try a joint observation

Run `python3 -BS tools/raw_demo.py` from the repository root or use the following
code with `src` on the Python import path.

```python
from solve import Session

s = Session()
raw = {
    "terminal": 'lamp maps to box\ncat maps to jar\nFile "/tmp/src/m.py", line 2, in make',
    "files": {"src/m.py": "def make():\n    bus.attach('lamp', build)\n    bus.attach('cat', run)\n"}
}
rows = s.submit({"world": {"raw": raw, "collection": "raw_relations"}})
print(s.submit({"text": "Select object in raw_relations where subject = lamp"})["answer"])
# ['box', 'build']
```

The query reaches both observations through the same name. The traceback
also points to the function enclosing the indicated line. The full
[example output](../benchmarks/raw/demo.json) includes the input and proof locations.

| Subject | Relation | Object | Evidence |
|---|---|---|---|
| lamp | maps to | box | Transcript line 1, two examples |
| lamp | bus.attach | build | src/m.py line 2, two examples |
| terminal | frame | src/m.py#make | Transcript line 3 and the enclosing Python definition |

## What Cawl learns

1. A lexical tokenizer splits short text lines. A static Python syntax reader
   supplies paths, qualified definitions, parameters, calls, imports and
   two-argument call records. It never imports or runs the supplied files.
2. Groups of distinct records with a common length, token and position can
   suggest a relation. Cawl requires exactly two varying positions in
   records of three to seven tokens. The shared literals supply the name.
   Repeated copies of the same observation do not establish a pattern.
3. The existing rewrite grammar learns the projection from the construction
   to the pair of values. For three or more examples one pair is left out
   of fitting and checked afterward. All examples contributed to finding
   the pattern, so this is an internal consistency check. Multiple competing
   patterns for the same record suppress that edge.
4. Separate readers infer a key from distinct values in tabular and repeated
   named records. A file and line can be linked to an enclosing function.
   A qualified name or an unambiguous short name can resolve to a definition.
   Unresolved duplicate names remain candidates.

The relation names and argument slots are induced. The token boundaries,
syntax reader, two-slot assumption, field heuristics, ranking weights and
permitted actions are programmed. This learns recurring structure in context.
It does not establish the meaning of an unfamiliar operation, learn a new
edit or verify a causal relationship. Identical strings can conflate unrelated
entities. Python definitions retain file and scope information to reduce this risk.

## Session controls

- Submit `world.raw` with `terminal` and/or a `files` mapping of paths to text.
  The batch replaces earlier raw observations. Add `"extend": true` within
  `raw` to append transcript lines, replace files by name and recompute
  the graph. Use `context.raw` for one request, or `{"reset": true}` to
  reset the session.
- Use `world.collection` to read `raw_entities`, `raw_relations`,
  `raw_patterns` and `raw_summary`. Each edge has a subject, relation,
  object, origin, line, kind and support. Proofs refer back to the supplied
  data. Support is a count or multiplicity, never a calibrated probability.
- On a normal tool request use `"discover": true` beside `text` and `tools`.
  A matching successful text result extends the session's raw transcript.
  Tool errors, blank output and mismatched call IDs cannot supply facts.
  A call cannot request `remember` and discovery together. Treat output as
  untrusted and remove secrets before opting in.
- Raw batches accept a transcript of at most 256 KiB and up to 32 files
  totaling 4,000,000 bytes. Short-line induction scans at most 4,096 lines
  per input, skipping lines over 1,024 characters. Public views show at
  most 512 rows and about 64 KiB each. Check `raw_summary` for skipped
  lines and truncation. These counts apply to the supplied data. Unavailable
  files and omitted previews may still hide other possibilities.

## Where evidence affects actions

```python
s.submit({"world": {"raw": {"files": {
    "/app/a.csv": "city,stock\nLima,3\nParis,8\n",
    "/app/b.csv": "city,owner\nLima,Nia\nParis,Ed\n"
}}}})
first = s.submit({
    "terminal": "Convert the CSV with stock to JSON and save to out.json",
    "discover": True
})
```

The first request for a file operation still needs a [tool host](terminal.md).
Cawl can infer a missing input for a tabular output when extension and field
matches pick one visible file below `/app`. It declines ties and skips this
inference on clipped relation views or skipped lines. The workflow re-reads
the actual file, creates the requested destination exclusively and checks the
bytes. An explicit output and a supported operation are still required.

```python
repair = Session().submit({"repair": {
    "issue": raw["terminal"], "files": raw["files"], "discover": True
}})
print(repair["trace"]["discovery"])
```

Repair builds a fresh graph from the issue and the top 20 Python files
returned by the original lexical ranker. It uses the issue as the transcript,
including pasted stack traces. It does not run a shell or reuse an earlier
terminal batch. Positive evidence of each kind votes once per file. The
bonus multiplies the sum of weights by the largest original score capped
at 200. The top five files go to the unchanged repair rules.

| Evidence | Weight |
|---|---:|
| Enclosing traceback frame | 1.50 |
| Qualified symbol | 0.80 |
| File reference | 0.65 |
| Matching parameter and function | 0.25 |
| Inferred pair with an argument in the issue vocabulary | 0.24 |
| Unique short name within the shortlist | 0.16 |

Inspect `trace.discovery.previous`, `trace.discovery.anchors` and
`trace.ranking` to compare paths, contributing edges and bonuses.
The worked example can locate a function without knowing how to fix it.
