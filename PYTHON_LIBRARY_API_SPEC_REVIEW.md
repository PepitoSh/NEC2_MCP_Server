# Python Library API Spec Review

Reviewed: `.kiro/specs/python-library-api/requirements.md` and `design.md`

## Verdict

The specification is directionally suitable: a per-instance `Simulator` wrapper over the existing `model_manager` plus dataclass results and exceptions is a good fit for this codebase. The current internals already accept an injected `ServerState`, so state isolation is achievable without disturbing the MCP server.

It is not yet complete enough for low-risk implementation. Several requirements and design choices conflict with existing model names, module boundaries, and return formats. The largest risks are plotting/beamwidth reuse, exception classification, test scope, and the lack of a task plan.

## Major Findings

### 1. The design promises both direct `model_manager` use and base64 decoding from tool handlers

The architecture says `Simulator` calls `model_manager` directly and avoids module-level singleton state. That works for create/run/get/save/load/optimize, because those functions accept `ServerState`.

However, plotting and beamwidth are implemented in `tools.py`, not `model_manager.py`, and those handlers use the module-level `_state` and `_watermark_config`. The design then says plot methods should decode base64 back to bytes, but base64 encoding only happens in `tools.py`; renderer calls already return raw bytes.

Why this matters:

- Calling `tools.plot_impedance`, `tools.plot_radiation_pattern`, or `tools.get_beamwidth` would violate Requirement 1 state isolation.
- Reimplementing that logic inside `api.py` is more than simple response unwrapping and increases duplication.
- The design does not specify whether the library should support watermarks, ignore them, or accept per-instance watermark config.

Recommended fix:

- Explicitly state that `api.py` reuses `renderers`, `beamwidth.compute_beamwidth`, and small extraction/helper logic without calling `tools.py`.
- Or relax the additive-only rule and extract shared stateless plotting/beamwidth helpers from `tools.py`.
- Remove the base64 decoding step if renderers are called directly.

### 2. The public frequency API does not match existing validation models

Requirement 3 exposes `frequency_mhz` and `frequencies_mhz`, but `models.FrequencySpec` currently accepts `single_mhz`, `list_mhz`, and `sweep`.

Why this matters:

- The design says to reuse existing Pydantic models but does not define the adapter mapping.
- A direct `FrequencySpec(**kwargs)` call from the proposed signature would fail.

Recommended fix:

- Add an explicit mapping rule:
  - `frequency_mhz` -> `single_mhz`
  - `frequencies_mhz` -> `list_mhz`
  - `sweep` -> `sweep`
- Include tests for zero, one, and multiple frequency spec arguments.

### 3. Accepted input object types are underspecified

The requirements allow dicts or existing Pydantic objects for wires, sources, loads, ground, sweep, and metadata. The design signatures mostly show `dict` and `List[dict]`, and do not define how already-instantiated Pydantic models are handled.

Why this matters:

- Pydantic v2 may accept model instances in nested fields, but the API contract should not leave this to accident.
- Type hints will be less useful than promised unless they include the accepted model types.

Recommended fix:

- Update signatures and docs to use unions such as `List[dict | WireDefinition]` and `dict | GroundModel | None`.
- Define whether the library exports these existing input model classes from `__init__.py` or expects callers to import from `nec2_mcp_server.models`.

### 4. Exception classification is too message-fragile

The design classifies `model_manager` failures by matching error strings. It maps only a few patterns to `ModelError` or `ValidationError`, and sends all other errors to `SimulationError`.

Why this matters:

- `save_model` can return `"Metadata required..."`, which is a validation/configuration error, not a solver error.
- `load_model` parse errors should be `ValidationError`, but many parser messages may not match the proposed table.
- `optimize_antenna` can return `"wire_index ... is out of range"` or `"Unknown metric..."`, which should not be `SimulationError`.
- Requirement 13 says documented failures must not raise raw Python exceptions or return error dicts, so this needs to be deterministic.

Recommended fix:

- Add a classification table for every known error response from `model_manager`.
- Prefer pre-validating known user errors in `Simulator` before delegation.
- Consider a helper like `_raise_for_response(response, default=SimulationError)` with method-specific default exception classes.

### 5. Requirement 15 contradicts itself and omits test files

Requirement 15.1 says the library consists of new files plus an updated `__init__.py`; 15.2 says existing test files must not be modified. The design later requires new tests: `tests/test_api.py` and `tests/test_api_properties.py`.

Why this matters:

- Updating `__init__.py` is modifying an existing file, even if small and intended.
- The implementation plan needs permission to add tests, otherwise the testing strategy conflicts with the additive-only acceptance criteria.

Recommended fix:

- Reword to: "Production behavior is additive; only `src/nec2_mcp_server/__init__.py` may be modified among existing source files."
- Explicitly allow new test files.
- State that existing tests must continue to pass unchanged.

### 6. No implementation tasks exist yet

The spec folder has `requirements.md` and `design.md`, but no `tasks.md`.

Why this matters:

- This feature touches API design, validation adapters, renderer plumbing, result mapping, and tests. Without tasks, implementation order and acceptance checkpoints are unclear.

Recommended fix:

- Add `tasks.md` before implementation.
- Include tasks for exceptions, dataclasses, validation adapters, each `Simulator` method group, plotting/beamwidth helper strategy, package exports, and tests.

## Completeness Gaps

### Result dataclasses need exact schemas

The design names dataclasses but does not fully resolve all fields:

- `SimulationResult` mentions impedance data but not warnings from `run_simulation`.
- `ImpedanceResult` omits `reference_impedance_ohms` and `min_swr` value even though `model_manager.get_impedance` returns both.
- `OptimizationResult` does not include metric name, optimized parameter, bounds, or frequency, which may matter to callers handling multiple optimizations.
- `BeamwidthResult` has optional E/H plane sub-results, but Requirement 14 says no optional fields that should always be present. The design should define which fields are optional by method parameters.

Recommended fix:

- Add a complete field table for every result dataclass.
- Decide whether response metadata such as warnings and reference impedance are part of the stable API.

### Save/load semantics need tightening

Native save currently requires metadata unless prior native metadata exists in state. The requirements call metadata optional, but do not mention this conditional requirement.

Load behavior also differs by format:

- Native load can preserve simulation results.
- NEC load clears simulation results.
- Both replace current state only after parse/rebuild success.

Recommended fix:

- Document native metadata as required for first native save.
- Specify whether loaded simulation results, comments, and metadata are retained in the library API.
- Add tests for failed load preserving the previous model.

### Plotting behavior is incomplete

The plotting requirements do not specify:

- What happens when `plot_radiation_pattern(..., plot_type="3d_surface", format="png")` is called.
- Minimum rectangular grid requirements for 3D surfaces.
- Whether `width` and `height` are ignored for 3D.
- Whether one frequency is auto-selected and multiple frequencies require `frequency_mhz`.
- Whether `plot_geometry` supports width/height or watermarks.

Recommended fix:

- Mirror the existing tool behavior explicitly, including auto-selection and grid constraints.
- Either reject irrelevant format/size parameters for 3D or document that they are ignored.

### Concurrency and thread safety are not fully addressed

Requirement 1 discusses multiple instances and no shared mutable state. It does not say whether a single `Simulator` instance is thread-safe, nor does it discuss PyNEC native object safety.

Recommended fix:

- State that instances are isolated but not guaranteed thread-safe unless protected by the caller.
- If true thread safety is required, add a per-instance lock around PyNEC context mutation.

### Packaging and public API surface are light

The package currently has an almost empty `__init__.py`, and `pyproject.toml` exposes only the package. The spec does not mention:

- Versioning impact.
- Whether `py.typed` should be added for type checkers.
- Whether result and exception classes are exported at package root.
- Minimal usage examples in README or docs.

Recommended fix:

- Add `py.typed` if this API is intended to be typed for users.
- Export `Simulator` and exceptions at root; decide whether to export result dataclasses and input models too.
- Add at least one short library usage example to documentation.

## Suitability Assessment

### Suitable

- Per-instance `ServerState` is compatible with existing `model_manager` functions.
- Dataclass results are appropriate for a library-facing API.
- Exception-based handling is a good improvement over MCP response envelopes for Python callers.
- The feature can be mostly additive if plotting/beamwidth reuse is handled carefully.

### Needs revision before coding

- Plotting and beamwidth architecture.
- Field-name adapter rules for existing Pydantic models.
- Exhaustive result dataclass schemas.
- Method-specific exception classification.
- Additive-code wording and test permissions.
- A concrete task breakdown.

## Suggested Next Steps

1. Update `design.md` to resolve plotting/beamwidth reuse without touching `tools._state`.
2. Add exact dataclass field tables and adapter mappings.
3. Add a `tasks.md` for staged implementation and verification.
4. Tighten Requirement 15 to allow `__init__.py` and new tests.
5. Add tests for state isolation, import/export surface, exception classes, frequency mapping, save/load metadata behavior, and plotting return types.

