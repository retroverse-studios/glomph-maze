# Documentation status

Current, maintained documents:

- `README.md` (repo root) — project overview, C build.
- `python/README.md` — the primary Python implementation.
- `AUDIT.md` (repo root) — 2026-10 full code audit and resolutions.
- `AGENTS.md` (repo root) — conventions for contributors/agents.
- `CHANGELOG.md` (repo root) — release history.

Everything else in `docs/` is historical. Working notes, analyses and
plans from the 2025-26 C refactoring work and earlier. They describe
the codebase as it was at the time. File counts, module names and
plans may no longer match. Kept as a record, not as guidance.
Notable records: `MYMAN_ANALYSIS.md` (upstream archaeology),
`REFACTORING_STATUS.md`, `PHASE_*` summaries, `AUDIO_*` notes
(`AUDIO_RECOMMENDATION.md` is the decision of record),
`ship_of_theseus.md` (refactoring philosophy).

`scripts/` holds asset utilities (`asc2txt.py`, `bitmap*.py`,
`fnt2bdf.c`) and one-shot modernization helpers
(`modernize_headers.sh`, `remove_feature_flags.py`) — the latter two are
finished codemods, kept so the transformations stay reproducible.
