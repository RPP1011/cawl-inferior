# A shared world for text and images

For programs over records, text, images and tool responses, see [Computing over a shared world](world-programs.md).

A session can now remember one visual observation, a legend and a sequence of events. Cawl links the places in a story to visual objects by description. It can follow a change in ownership, update an object's position and answer a spatial question using the same map.

Run the bundled example without dependencies.

```sh
python3 -BS tools/world_demo.py
```

The truck is at a warehouse represented by a red circle. The blue square represents the hospital. The answer is **Southeast**. Each step refers to the text clauses and scene measurements it used.

## Try a dialogue

Run `python3 -BS src/solve.py` and send each line separately.

```jsonl
{"world":{"scene":{"instances":[{"concept":"red circle","position":[40,80]},{"concept":"blue square","position":[160,120]},{"concept":"green star","position":[200,30]}]}}}
{"world":{"facts":"The red circle represents a warehouse. The blue square represents a hospital. The green star marks a station."}}
{"world":{"facts":"A truck is currently at the warehouse. The truck picked up the parcel."}}
{"world":{"question":"Which direction should the truck travel to reach the hospital?"}}
{"world":{"facts":"The truck went to the station."}}
{"world":{"question":"Where is the parcel relative to the hospital?"}}
{"world":{"question":"Who has the parcel?"}}
{"world":{"inspect":true}}
```

The first direction is `Southeast`. After the move the parcel is `Northeast` of the hospital, and its holder is `truck`. The inspection request shows scene objects, bindings, the ordered text history and current locations.

To try a local image, install the [optional CPU dependencies](spatial.md). The `markers` reader expects colored marks with labels printed above them. It requires Tesseract with English data. `blocks` reads a flat-color square board. `symbols` uses the fitted SpatialMap color and shape templates and requires the downloaded training file. `labels` reads up to 64 OCR lines.

```sh
.venv/bin/python tools/world_demo.py --reader markers --image map.png --jsonl
```

In that session, send the legend, facts and question as JSON Lines. The image is already loaded. For an asset service, send `{"world":{"scene":"frame7"}}` to `src/solve.py` instead. Resolve the opaque ID using a trusted host and return the image reader's JSON with the [matching tool call ID](tools.md). Only the host sees the image file. Failed or malformed tool results leave the previous world intact.

## Facts the story cannot apply

A fact outside the event grammar is kept instead of rejected. The reply lists its path under `unread`.

```jsonl
{"reset":true,"world":{"facts":"Paris is the capital of France. Ann is taller than Bob. The book is in the kitchen."}}
{"world":{"collection":"fact_claims"}}
{"world":{"collection":"fact_residue"}}
{"world":{"facts":"The book was teleported to Mars."}}
{"world":{"question":"Where is the book?"}}
```

`fact_claims` holds readings the story has no use for, such as `gt` for Ann and Bob. They come from the existing event patterns and can be wrong. `fact_residue` holds the literal text of facts with no reading, with non-ASCII characters and backslashes escaped. Offsets refer to the stored fact.

The last question returns null. An unread fact blocks an answer when it shares a content word with the question, the answer or its evidence, or contains a word such as “it” or “everything”. A pronoun cannot refer back across an unread fact. This check compares words, so it can block a safe answer, and it can miss a relevant fact that shares no words. Programs over `events`, `entities`, `places` and `perspectives` still compute, and list all unread paths.

Every language request also has a [literal reading](../src/rulelab/language/observe.py) whose spans rebuild the input exactly. No rule uses those spans yet.

## Model and limits

* [SharedWorld](../src/shared_world.py) extends the existing visual grounding. It keeps up to 128 short text clauses and one scene of up to 64 objects. An update reconstructs the event model using [language.parse](../src/language.py) and [World.apply](../src/scene.py). It accepts location, pickup, handoff, containment and placement events, plus explicit landmark bindings. Use simple declarative sentences in chronological order.
* Each spatial query follows the object's holder and location, resolves a place to its visual marker, and queries the x and y orderings. The statement “X represents Y” associates the unique visual description X with the name Y. Locations with missing or ambiguous markers stay unresolved. Visual y increases downward. A bearing is a direction between centers. It does not guarantee a traversable route.
* A replacement scene retains the text and resolves descriptions again. There is no visual tracking across frames. Avoid relying on a numbered marker ID across replacements. Conflicting definitions for the same place are rejected. Use `{"world":{"clear":true}}` to start another story without forgetting learned grammar. `{"reset":true}` clears the session. Top-level `scene` and chat requests remain separate.
* The [map operations](../src/map_queries.py) can count or select objects in a quadrant and follow a single, unbranched highlighted route on a unit grid. A legend such as “Green block marks S. Red block marks E. Blue block marks the path.” defines the roles. The path must be explicitly marked. A learned command such as `{"world":{"run":"zup twice","start":"truck"}}` uses [the existing teachable grammar](spatial.md) and returns the destination landmark when it has a unique binding.
* The parser recognizes a limited set of phrasings. Unsupported, ambiguous or incomplete requests can return null. A mistaken detection can also yield a wrong answer. Paths in `evidence` identify the supporting observations and clauses, without certifying that detection was correct.

See [evaluation and reproduction](world-evaluation.md) for the external benchmarks and controlled tests.
