# Deferred Spec/Design Issues

Items from `spec_design_scrutiny_report.json` that were noted but not addressed immediately. Handle during relevant future work.

---

## SPEC-DESIGN-002: Core design doc stale (High)
`.kiro/specs/nec2-mcp-server/design.md` still describes 4 tools (Phase 0). Should reflect 6 tools (with save/load) and the extended ServerState. Also has a duplicate `simulation_results` field.
**When to fix:** Next time the core design doc is touched, or as part of a general doc cleanup sprint.

## SPEC-DESIGN-005: EZNEC manual test protocol undefined (High)
Requirement 7.11 requires manual EZNEC testing but defines no reproducible protocol (named decks, expected screenshots, EZNEC build).
**When to fix:** Before any v1.0 release or EZNEC compatibility claim. Define a `tests/eznec/` folder with reference .nec files and a TESTING.md protocol document.

## SPEC-DESIGN-006: Pattern array schema contradiction (Medium)
Core spec Req 6.5 vs 6.9 says the pattern array is both homogeneous points and can contain metadata entries. Implementation uses homogeneous array (correct). The requirement text should be fixed.
**When to fix:** Next core spec revision.

## SPEC-DESIGN-007: Convergence warning untestable as written (Medium)
Requirement 6.7 implies NEC2-native convergence detection, but only negative-resistance heuristic is available via PyNEC. Should rewrite as "best-effort heuristic."
**When to fix:** Next core spec revision.

## SPEC-DESIGN-010: Dependencies not in pyproject.toml (High)
matplotlib and plotly are not yet in `pyproject.toml`. They don't need to be until Phase 2 implementation starts.
**When to fix:** First task of Phase 2 implementation should add these dependencies.

## SPEC-DESIGN-014: Installation guidance conflicts (High)
`NEC2_MCP_SERVER.md` describes `pip install nec2-mcp-server` (aspirational), while README/install.bat describe source build (reality). PyNEC has no pre-built Windows wheels.
**When to fix:** When/if the package is actually published to PyPI, or when installation docs are next revised.

## SPEC-DESIGN-015: GPL/SaaS legal assertion (Medium)
`NEC2_MCP_SERVER.md` makes a categorical statement about GPL SaaS obligations. Should be softened to "consult counsel."
**When to fix:** Next revision of the integration guide.


## SPEC-DESIGN-RERUN-006: Watermark image validation underspecified (Medium)
WatermarkConfig accepts image_base64 with no maximum size, MIME validation, or sanitization constraints. Should specify max encoded size (e.g., 100KB), accepted formats (PNG only to avoid SVG XSS in HTML output), and reject oversized images.
**When to fix:** During Phase 2 implementation, in the watermark task.

## SPEC-DESIGN-RERUN-008: Test count inconsistency (Low)
README/roadmap say 315 tests, Phase 2 design says 314. Actual count is 314 (post-scrutiny-fixes). Avoid embedding volatile test counts in long-lived specs.
**When to fix:** Next time README is updated. Consider removing exact test counts from specs.
