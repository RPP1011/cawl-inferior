# Comparing JavaScript and Python in the shared world

A `.js` path in `world.source` selects the JavaScript reader. It parses a small grammar into the same syntax nodes that Cawl uses for Python. Both readers use the same symbol index, assignment and call walker, alias tracking, branch joins and input mutation check. Reading a source file does not execute it and requires no Node installation.

## Follow an alias

Run this from the repository root.

```sh
PYTHONPATH=src python3 -BS - <<'PY'
from solve import Session

code = """const twice = (x) => x * 2;
function update(buf, x) {
    const alias = buf;
    if (x > 0) {
        alias.push(twice(x));
    }
    return alias;
}"""
s = Session()
s.submit({"world":{"source":{"path":"lib/update.js","text":code,"focus":"update"}}})
for query in ("Select callee in calls", "Select source in flows where kind = mutate",
              "Select subject in constraints where kind = input"):
    result = s.submit({"text":query})
    print(query, result["answer"], result["evidence"])
PY
```

The calls are `alias.append` and `twice`. The first name is the canonical spelling for a one-argument array append whose return value is discarded. Its evidence points to the original `push` call on line 5. The mutation names `alias`, and the input constraint names `buf` because both bindings share an identity. This constraint flags a possible side effect. Whether it is a bug depends on the caller's contract.

Change `const alias = buf` to `const alias = []` and the mutation stays, while the input constraint disappears. The new array has its own identity. A branch assigning two different arrays also leaves no definite input identity after the join.

## What was checked

```sh
python3 -BS -m unittest discover -s tests -p 'test_javascript_source.py' -v
```

[The six paired examples](../tests/test_javascript_source.py) load each program into a separate session. They compare every row of each source table in order, discarding source positions and renumbering location-based identity tokens in order of first observation. Renumbering preserves all equality relationships. Scope and variable names, expression text, argument binding, control predicates and mutation targets remain in the comparison. A separate test checks file and UTF-8 offsets against the original JavaScript.

| Pair | Behavior compared | Matching rows per language |
| --- | --- | ---: |
| Alias | Append through a second name and call a helper | 28 |
| Allocation | Append to a new local array | 26 |
| Write | Update an array slot and read it back | 16 |
| Branch | Join two possible identities | 28 |
| Numeric | Preserve grouping, sign and precedence | 9 |
| Forward | Bind arguments to a helper declared later | 18 |
| Total | Six pairs | 125 |

Nine of the eleven source tables contained rows. Bases and inheritance were empty in both languages. These are small, authored representation tests. Matching static facts alone cannot establish runtime equivalence, coverage on ordinary JavaScript repositories or code-generation accuracy.

## Where the correspondence holds

- Use named top-level functions or `const` arrow functions with parenthesized, simple positional parameters. Calls to local functions must match the declared arity. External calls only provide syntax facts. Parameter `required` describes the expected positional contract. JavaScript itself can accept missing arguments.
- The reader handles initialized function-level `let` and `const` bindings, reassignment, direct calls, returns, arrays, single indexed reads and writes, and braced branches with numeric comparisons. Statements need explicit semicolons. Branch-local declarations and implicit semicolon insertion are outside the grammar.
- Arithmetic assumes exact integers within the JavaScript safe range, including intermediate results, with numeric operands for addition, subtraction, multiplication and ordering. The parser bounds integer literals. It cannot verify runtime types, coercions or overflow. Equality and general truthiness tests are rejected.
- Array operations assume ordinary dense arrays with standard methods and in-range nonnegative integer indices. Literal negative indices, sparse array literals and using the result of `push` are rejected. A variable index still requires the caller to respect the domain. Objects with custom methods, proxies and implicit conversions are outside the assumptions.
- The reader accepts up to 64 KiB of LF or CRLF source with ASCII identifiers, bounded nesting and bounded expression depth. It rejects unsupported syntax before replacing the current source tables. Use a JavaScript validator for complete syntax checks.
- Python protocol checks, library import resolution, repair and execution remain Python-specific. Loading another module replaces the source view. Original language and file are retained in table origins and source evidence.
