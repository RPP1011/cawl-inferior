# HTML and rendered layout in one world

Cawl can use a control's accessible name to ask where the control appears on screen. The name comes from a short HTML fragment. A separate image reader supplies text detections and coordinates. The [existing spatial interpreter](spatial.md) compares their centers.

## Try a reversal

Run `python3 -BS src/solve.py` and enter each line in one session.

```jsonl
{"world":{"html":"<main><button aria-label=\"Export\">Cloud</button> <button aria-label=\"Submit\">Lake</button></main>","collection":"html_nodes"}}
{"text":"Select text from html_nodes where role = button"}
{"world":{"question":"Is Export left of Submit?"}}
{"world":{"scene":{"origin":"authored","instances":[{"concept":"Lake","position":[123,85]},{"concept":"Cloud","position":[668,85]}]},"question":"Is Export left of Submit?"}}
{"world":{"scene":{"origin":"authored","instances":[{"concept":"Lake","position":[679,85]},{"concept":"Cloud","position":[131,85]}]},"question":"Is Export left of Submit?"}}
```

The document lists Cloud before Lake. With no geometry the answer is unknown. The first observation places Lake on the left, so Cawl answers **no**. The replacement scene moves Cloud to the left, changing the answer to **yes**. Inspect `steps` and `evidence` for the HTML rows and scene objects. Text alone never supplies pixel coordinates.

## Comparing the readers

The [controlled experiment](../tools/html_comparison.py) has six printed word pairs at six different font sizes. For each pair, independently swap the source order, the direction of a host CSS flex row and the assignment of two `aria-label` values. This yields 48 authored cases with **12 distinct screenshots**. The same fragment can render either way. The same screenshot can name its controls either way.

Chromium rendered each case offline with JavaScript disabled. Only the host received CSS. The [existing labels reader](../tools/diagram_readers.py) applied Tesseract to screenshot pixels. Each test started a fresh Cawl session with the fragment, the OCR scene or both. The model received no DOM coordinates, answers or order flags. Four questions were identical across conditions. A separate control compared the sorted, case-folded words via each reader's native table.

| Correct out of 48 | HTML | Pixels | Both |
| --- | ---: | ---: | ---: |
| Recover both printed words, ignoring order | 48 | 40 | 48 |
| Recover button text in source order | 48 | 0 | 48 |
| Read the explicit accessible name | 48 | 0 | 48 |
| Compare horizontal positions by printed text | 0 | 40 | 40 |
| Compare horizontal positions by accessible name | 0 | 0 | 40 |

All misses on the four shared questions were abstentions. The source questions use the HTML table, so their pixel-only scores indicate missing evidence. On the last question, the combined route answered both sides of **20/24** layout reversals with fixed HTML and **20/24** accessible-name swaps with identical pixels. The eight joint misses all involved the 10 px pair. OCR read “Filter” as “Fier” or “iter”. Font and wording covary, so the experiment cannot isolate the cause. These small correlated fixtures test joining evidence. They give no estimate of accuracy across general websites.

## Boundaries

The [reader](../src/html_world.py) uses the standard library. It never loads resources, executes scripts or interprets CSS. The bounded `html_nodes` table records a source index, parent, tag, ID, simple role, descendant text, label and label source. Label lookup covers explicit `aria-labelledby` text references, `aria-label`, `label for`, image `alt` and descendant text. It omits script, style, template and explicitly hidden subtrees and excludes input values. It cannot determine visibility from styles or calculate the full browser accessibility tree. Some valid HTML with omitted end tags or unresolved references is rejected.

Input limits are 64 KiB, 512 elements, 32 levels and the [shared table limits](world-programs.md). Use balanced fragments. With both observations present, a unique explicit label binds through normalized text to a single detection in the current scene. Missing detections, conflicting names and duplicate independent text occurrences cause abstention. No fuzzy matching, tracking or learned HTML policy is involved. Both observations persist independently until replaced. Clear the world when changing pages to avoid stale context.

## Reproduce

Run the first command with stock Python. The second needs Chromium on PATH, Tesseract with English data, Playwright, NumPy and OpenCV. See the [recorded versions and scores](../benchmarks/html/results.json). The third command rechecks fixture contents and PNG digests, then replays Cawl from the saved OCR scenes without a browser. It trusts the saved OCR transcription.

```sh
python3 -BS -m unittest discover -s tests -p 'test_html_world.py'
python3 -B tools/html_comparison.py --out /tmp/cawl-html
python3 -BS tools/html_comparison.py --audit /tmp/cawl-html
```
