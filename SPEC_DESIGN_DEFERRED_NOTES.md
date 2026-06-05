# Deferred Spec/Design Issues

Items from `spec_design_scrutiny_report.json` that were noted but not addressed immediately. Handle during relevant future work.

---

## Resolved

### ~~SPEC-DESIGN-010: Dependencies not in pyproject.toml~~ ✅
matplotlib and plotly are now in `pyproject.toml` as of v0.3.0.

### ~~SPEC-DESIGN-RERUN-008: Test count inconsistency~~ ✅
Removed exact test counts from specs. README now reflects actual count (644+).

### ~~SPEC-DESIGN-RERUN-006: Watermark image validation underspecified~~ ✅
WatermarkConfig now validates via Pydantic model in `renderers/watermark.py`. Implemented during Phase 2.

### ~~SPEC-DESIGN-002: Core design doc stale~~ ✅
`.kiro/specs/nec2-mcp-server/design.md` refreshed to describe all 11 tools, extended ServerState, persistence layer, renderer factory, optimizer, and test profiles. Done 2026-06-05.

### ~~SPEC-DESIGN-006: Pattern array schema contradiction~~ ✅
Core spec Req 6.9 updated: changed "metadata entries" to "error response" matching the implementation. Done 2026-06-05.

### ~~SPEC-DESIGN-007: Convergence warning untestable as written~~ ✅
Requirement 6.7 rewritten to explicitly describe the negative-resistance heuristic and note PyNEC binding limitations. Done 2026-06-05.

### ~~Renderer imports not lazy~~ ✅
`renderers/__init__.py` refactored to use string-based module/class registration with `importlib.import_module()` on first use. matplotlib/plotly no longer imported at package load time. Done 2026-06-05.

### ~~Brent's method claim in specs~~ ✅
Removed from requirements intro, glossary marked as deferred, Req 6.6 updated to golden section only. Design docs updated. Done 2026-06-05.

### ~~Optimizer gain uses get_gain() instead of get_gain_tot()~~ ✅
`_get_max_gain_from_state()` fixed to use `rp.get_gain_tot()` for full n_theta × n_phi coverage. Done 2026-06-05.

### ~~No pytest markers or test profiles~~ ✅
Added `unit`, `property`, `integration`, `pynec`, `rendering`, `slow` markers to `pyproject.toml` with documented profile commands. Done 2026-06-05.

---

## Open

### SPEC-DESIGN-005: EZNEC manual test protocol undefined (Medium)
Requirement 7.11 requires manual EZNEC testing but defines no reproducible protocol (named decks, expected screenshots, EZNEC build).
**When to fix:** Before any v1.0 release or EZNEC compatibility claim. Define a `tests/eznec/` folder with reference .nec files and a TESTING.md protocol document.

### SPEC-DESIGN-014: Installation guidance conflicts (Low)
`NEC2_MCP_SERVER.md` describes `pip install nec2-mcp-server` (aspirational), while README/install.bat describe source build (reality). PyNEC has no pre-built Windows wheels.
**When to fix:** When/if the package is actually published to PyPI, or when installation docs are next revised.

### SPEC-DESIGN-015: GPL/SaaS legal assertion (Low)
`NEC2_MCP_SERVER.md` previously made a categorical statement about GPL SaaS obligations. Now softened to "consult legal counsel."
**Status:** Partially addressed in v0.3.0 doc update. May need further legal review.

### Watermark docs omit "center" position (Low)
`WatermarkConfig` supports `"center"` in addition to four corner positions. Some root docs list only the corner positions.
**When to fix:** Next README/integration guide update.

### Markdown encoding artifacts (Low)
Several Markdown files display mojibake sequences (`â€"`, `â‰¥`, box-drawing artifacts) from encoding issues.
**When to fix:** Next doc cleanup pass. Normalize all docs to UTF-8.

### Radiation pattern rp_call_count fallback scan (Medium)
`get_radiation_pattern()` tracks `rp_call_count` and falls back to scanning result indexes 20..0 when direct retrieval fails. This is pragmatic but brittle for long sessions.
**When to fix:** Consider rebuilding a fresh context for pattern extraction, or maintaining a stronger frequency→index mapping. Low priority since the current approach works for typical usage patterns.

