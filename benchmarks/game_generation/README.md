# Can Cawl make a game from a short article?

**0 of 4 playable games.** We used [Cawl at 86282e4](https://github.com/RPP1011/cawl-inferior/commit/86282e445e722d260ce5f88c2aa3a296d4dfb02d) with the optional WordNet dictionary. These are small, hand-authored diagnostic cases. All four articles are included here. No implementation, game-specific parser or solver was supplied to Cawl.

## From request to world

For each title, we asked “Make a playable Python game called Cinder Ribbon.” with the relevant name. In fresh sessions we tried the request alone, the request followed by the article, and the request with a search tool available. All twelve responses were chat clarifications. Cawl initiated **0/4 lookups** on the tool-enabled requests.

In a separate assisted run we explicitly asked “Search for Cinder Ribbon” with discovery enabled. Cawl proposed `search({"query": "Cinder Ribbon"})`. The host matched the title exactly and returned [the article](cinder_ribbon.txt) with the same call ID. Cawl echoed the text and staged an observation. The world recorded four relations including `W → moves → north.` from line 5. No record described moving the head, growing on a coal or losing on collision.

The same guided search worked for all four titles. Across the four worlds we observed 17 raw relations, zero registered actions and zero transition models. Each session returned another chat clarification when asked to make the game again. Separately, sending each article through `world.facts` failed validation. [Machine-readable results](results.json) include calls, operations, world rows, emitted code and observed outcomes. Random transport IDs are omitted.

## Check the game logic separately

The [text interpreter](../../src/rulelab/interpreter.py) enters synthesis on a Python header or inferable examples. We supplied `def play(commands: str) -> str:` and a contract asking for the status after a command sequence, stopping at the first terminal state. The valid statuses were `playing`, `won`, `lost` and `drawn`. This requires less than a playable application. No input loop or renderer is required.

Using only the retrieved world plus the signature and contract yielded four clarification requests. Supplying the full article again inside the docstring in **fresh sessions** produced three unverified Python functions.

| Article | Raw relations after lookup | Function from inline docstring | Correct replays |
|---|---:|---|---:|
| [Cinder Ribbon](cinder_ribbon.txt) | 4 | Removes uppercase characters | 0/8 |
| [Cloud Post](cloud_post.txt) | 2 | Shifts lowercase characters by two | 0/8 |
| [Tic-tac-toe](tic_tac_toe.txt) | 9 | Removes digits | 0/8 |
| [Drift Orchard](drift_orchard.txt) | 2 | Requested an example | No code |

For Cinder Ribbon, `DWD` should move east, north and east through all three coals and return `won`. The sandbox returned an empty string. Here is Cawl’s actual function.

```python
def play(commands):
    a = commands
    return ''.join(x for x in a if (not (x).isupper()))
```

All **24 executed checks failed**. Eight more had no candidate. A separate scoring function generated from “Return the sum of all the points” passed 3/3 sandbox checks.

## Does it use the rules?

- Swapping two controls per article changes 11 of 32 expected outcomes with the input strings held fixed. The other 21 should stay the same. Cawl generated identical source for all three functions and still abstained on the fourth game. The 24 rerun checks include 10 changed and 14 unchanged expectations.
- Changing “upper left” to “top left”, “shifts” to “moves” or “digit” to “number” preserved the rules. Each previously generated function disappeared. This suggests the chosen expressions depend on incidental wording.
- Providing two labeled examples per game, separate from the eight test strings, led to clarification on all four games. The traces confirm that Cawl read both examples each time.

The first dependency to test next is a reusable state transition in RuleLab. Given a state and a command, predict the next state and terminal status, with evidence for each change. Verify those predictions on short traces and swapped controls before rendering Python. An autonomous document lookup would still need to retain and resume the original generation request.

## Reproduce

Use the [dictionary setup](../../docs/resources.md) and the pinned Docker image in [world_execution.py](../../src/world_execution.py). Run from the repository root.

```sh
PYTHONHASHSEED=0 python3 -BS tools/game_generation/probe.py > /tmp/game-results.json
cmp /tmp/game-results.json benchmarks/game_generation/results.json
```

The [probe](../../tools/game_generation/probe.py) uses Cawl's existing network-disabled sandbox for generated functions. Use `--infer-only` to skip execution when Docker is unavailable. Two complete runs produced byte-identical results. The [cases](cases.json) define separate demonstrations, test labels, changes to those labels under a key swap, and the wording substitutions. The substitutions were chosen after inspecting the first failures. The controls diagnose these specific outputs and give no population estimate.
