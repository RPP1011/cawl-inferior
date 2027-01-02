# Runtime and session state

- Start with `solve.Session.submit`. It handles reset and pending tools before interpreting requests. Preserve one JSON reply per input line on stdout. Keep diagnostics inside the response or on stderr.
- Use `SharedWorld.stage` for new observations. Check validation and reserved names in `world_data.py`, program evaluation in `world_program.py`, and expiration of derived evidence when the revision changes. A failed turn must leave prior facts, grammar and saved state intact.
- `spatial.py` and `html_world.py` ground observations. `plan_progress.py` and `plan_store.py` track user plans. Tool results re-enter through the session. Keep host effects separate from interpretation and retain the Docker boundary in `world_execution.py`.
- `reason.py` reads optional dictionary and reference indexes. Test missing-resource behavior as well as populated indexes. Check `benchmarks/core.sha256` before editing, especially for `language.py` and `scene.py`.
