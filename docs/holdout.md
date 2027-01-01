# How far does the SpatialMap result transfer?

**Cawl solves the narrow coordinate task. Its image reader depends heavily on the drawing style, and the parser depends on the question form.** The original 1,000/1,000 was a development rerun because the errors informed the outline change.

## Frozen comparison

The solver, templates and readers were unchanged from `e666626`. The [test](../tools/spatial_holdout.py) was committed at `70e4d83` before scoring. Both readers fit color and shape templates from the same first 100 training diagrams. The original reader measures the colored fill. The newer reader includes dark outlines.

| Direction question | Fill correct | Outline correct | Outline abstained |
|---|---:|---:|---:|
| 1,000 previously unused SpatialMap training images | 979 | 1,000 | 0 |
| 500 separately rendered images on white | 384 | 324 | 176 |
| Same 500 layouts on light gray | 392 | 0 | 500 |

The direction question was “Where is the A relative to the B?” with color and shape names substituted for A and B. Both readers abstained on all missed direction questions. This table counts abstentions as misses.

* The additional SpatialMap rows were 600 through 1,599, indexed from zero. They use the same renderer. No decoded pixel arrays duplicated one another, the first 600 training rows or the two earlier test splits. The exact question text appeared in those previous rows for 216 of the 1,000 examples. This is an internal holdout.
* The new generator uses six to ten distinct colored shapes, varying sizes, and separate randomly permuted x and y coordinates. Its 125 base layouts each yield four paired variants with the same question and four different answers. Treat those variants as dependent. A deterministic guess based on the question alone gets at most 25%. The outline reader solved all four variants in 81 of 125 groups on white. It solved zero groups on light gray.
* The reader treats pixels with all channels at least 235 as background. On a three-object control, moving the gray level from 235 to 234 collapsed three connected components into one. The light-gray condition used 230. This is a targeted stress test.
* The outline change helped under the source renderer and hurt on both new backgrounds. The new generator uses the same color and shape vocabulary. It cannot establish accuracy on arbitrary diagrams or photographs.

## Isolating grammar and navigation

With exact names and centers for those same new layouts, Cawl scored 500/500 for the original direction wording, 500/500 for a left-of yes/no question, and 500/500 for a learned two-step walk. It abstained 500 times on the equivalent wording “In which direction is the A from the B?” This probes one paraphrase. The adapter uses a specific “relative to” construction.

The derived walk gives the start name and tests whether `zup twice` reaches the object two horizontal ranks to the right. The examples teach `twice` with left. The new layouts randomize the valid starting rank. The outline reader got 313 correct, 98 wrong and 89 abstentions on white. In contrast, starting from the leftmost named object on the 1,000 unused source images gave 1,000 correct. These are derived control tasks.

## Reproduce

Follow the [spatial setup](spatial.md) to install dependencies and fetch the three pinned map files using `--suite maps --download`. Run from the repository root.

~~~sh
.venv/bin/python tools/spatial_holdout.py > holdout.json
~~~

Keep these examples as regression checks after any fixes. Reserve fresh renderers and question forms for the next transfer estimate.
