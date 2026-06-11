# Implementation Plan: Python Library API

## Overview

Implement a Pythonic wrapper (`Simulator` class) around the NEC2 MCP Server internals, providing typed parameters, dataclass results, and exception-based error handling. Purely additive — no existing files modified except `__init__.py` exports.

## Tasks

- [x] 1. Create `src/nec2_mcp_server/exceptions.py` with exception hierarchy: `NEC2Error` base, `ValidationError`, `ModelError`, `SimulationError` subclasses. All inherit from `NEC2Error` which inherits from `Exception`. Add docstrings per design spec. **Validates: Requirement 13**

- [x] 2. Create `src/nec2_mcp_server/results.py` with all result dataclasses: `ModelInfo` (wire_count, source_count, load_count, ground_type, total_segments), `ImpedancePoint` (frequency_mhz, resistance_ohms, reactance_ohms, swr), `SimulationResult` (frequency_count, frequencies_mhz, impedance), `ImpedanceResult` (reference_impedance_ohms, impedance_points, min_swr, min_swr_frequency_mhz, bandwidth_2to1_mhz), `PatternPoint` (azimuth_deg, elevation_deg, gain_dbi), `PatternResult` (frequency_mhz, points, max_gain_dbi, max_gain_azimuth_deg, max_gain_elevation_deg, front_to_back_ratio_db), `PlaneBeamwidth` (beamwidth_deg, beam_center_deg, directivity_dbi, warnings), `BeamwidthResult` (frequency_mhz, e_plane, h_plane), `OptimizationResult` (optimal_value, achieved_metric, iterations, converged, goal_satisfied, warnings). All use `@dataclass` with type annotations. **Validates: Requirement 14**

- [x] 3. Create `src/nec2_mcp_server/api.py` with `Simulator` class scaffolding: `__init__` creates private `ServerState()`, implement `create_model()` (validate via CreateAntennaModelInput, delegate to model_manager.create_model, unwrap response, return ModelInfo), implement `load_model()` (pre-check content size, validate via LoadModelInput, delegate, unwrap, return ModelInfo), implement `save_model()` (pre-check has_model, validate via SaveModelInput, delegate, return content string), add private `_raise_for_response()` helper for error classification per design table. **Validates: Requirements 1, 2, 7, 8, 15**

- [x] 4. Implement `run_simulation()` with frequency adapter: keyword-only params frequency_mhz/frequencies_mhz/sweep mapped to single_mhz/list_mhz/sweep for FrequencySpec construction. Pre-check has_model → ModelError, validate via FrequencySpec, delegate to model_manager.run_simulation, unwrap, construct SimulationResult with ImpedancePoint list. Handle solver errors → SimulationError. **Validates: Requirement 3**

- [x] 5. Implement `get_impedance(reference_impedance=50.0)`: pre-check reference_impedance > 0 → ValidationError, pre-check has_results → ModelError, validate via GetImpedanceInput, delegate to model_manager.get_impedance, unwrap, construct ImpedanceResult with all fields. **Validates: Requirement 4**

- [x] 6. Implement `get_radiation_pattern(*, azimuth, elevation, frequency_mhz)`: pre-check has_results → ModelError, validate via GetRadiationPatternInput, delegate to model_manager.get_radiation_pattern, unwrap, construct PatternResult with PatternPoint list. **Validates: Requirement 5**

- [x] 7. Implement `get_beamwidth(*, frequency_mhz, plane, threshold_db)` using direct beamwidth.py calls: pre-check has_results and pattern data → ModelError, implement frequency auto-selection, duplicate E/H plane extraction helpers as private methods, call beamwidth.compute_beamwidth() directly, construct BeamwidthResult. **Validates: Requirement 6**

- [x] 8. Implement `plot_impedance(plot_type, *, format, reference_impedance, width, height)` using direct renderer calls: pre-check has_results and ≥2 freq points → ModelError, validate params → ValidationError, duplicate _compute_swr_values and _find_swr_bandwidth_edges as private helpers, extract/sort data from state, call get_renderer(plot_type).render_X(watermark=None, width_px, height_px), return result.image_bytes directly. **Validates: Requirement 9**

- [x] 9. Implement `plot_radiation_pattern(plot_type, *, frequency_mhz, plane, format, width, height)` using direct renderer calls: pre-check pattern data → ModelError, frequency auto-selection, for polar/rectangular extract plane cuts and call renderer returning image_bytes, for 3d_surface validate ≥4×4 grid and call render_3d_surface returning html_content. Ignore format/width/height for 3D. **Validates: Requirement 10**

- [x] 10. Implement `plot_geometry()` using direct renderer call: pre-check has_model → ModelError, extract wire dicts and feed point positions from state, call get_renderer("geometry").render_geometry(watermark=None), return result.html_content. **Validates: Requirement 11**

- [x] 11. Implement `optimize(wire_index, property, bounds, metric, frequency_mhz, *, tolerance, max_iterations, threshold, target_real, target_imag)`: pre-check has_model → ModelError, construct OptimizeAntennaInput, validate → ValidationError, delegate to model_manager.optimize_antenna, unwrap: all-failed → SimulationError, success → OptimizationResult. **Validates: Requirement 12**

- [x] 12. Update `src/nec2_mcp_server/__init__.py` to export Simulator, NEC2Error, ValidationError, ModelError, SimulationError with `__all__`. Create empty `src/nec2_mcp_server/py.typed` marker file. Verify `from nec2_mcp_server import Simulator` works and existing MCP tests pass. **Validates: Requirements 1.5, 15**

- [x] 13. Create `tests/test_api.py` with unit tests: smoke import test, create_model valid/invalid, run_simulation with/without model, frequency adapter mapping, get_impedance valid/missing, plot_impedance returns raw bytes (SVG/PNG magic), plot_geometry returns HTML, plot_radiation_pattern 3d_surface returns str, save_model native/nec, load_model round-trip, optimize with known dipole, verify existing MCP tests unaffected. **Validates: All requirements (verification)**

- [x] 14. Create `tests/test_api_properties.py` with Hypothesis property-based tests: P1 state isolation, P2 model metadata correctness, P3 invalid input → ValidationError, P4 model replacement discards results, P5 precondition enforcement, P6 simulation result structure, P7 native round-trip, P10 frequency mutual exclusion. All use @settings(max_examples=100, deadline=None). **Validates: Design correctness properties 1-10**

## Task Dependency Graph

```json
{
  "waves": [
    {"tasks": [1, 2], "description": "Foundation: exceptions and result dataclasses"},
    {"tasks": [3], "description": "Simulator scaffold with create/save/load"},
    {"tasks": [4, 10, 11, 12], "description": "Simulation, geometry, optimize, exports"},
    {"tasks": [5, 6], "description": "Data retrieval: impedance and pattern"},
    {"tasks": [7, 8, 9], "description": "Beamwidth and plot methods"},
    {"tasks": [13, 14], "description": "Tests: unit and property-based"}
  ]
}
```

## Notes

- Tasks 1-2 have no dependencies and can be done in parallel
- Task 3 depends on 1 and 2 (imports exceptions and results)
- Tasks 4-11 depend on 3 (Simulator scaffold must exist)
- Tasks 5-9 depend on 4 (need simulation results for testing)
- Tasks 7, 9 depend on 6 (need pattern data)
- Task 12 depends on 3 (api.py must exist to import from)
- Tasks 13-14 depend on 12 (full exports must be in place)
- Private helpers duplicated from tools.py: `_compute_swr_values` (~30 lines), `_find_swr_bandwidth_edges` (~40 lines), `_extract_e_plane_cut` (~20 lines), `_extract_h_plane_cut` (~20 lines). These are intentionally duplicated to avoid modifying tools.py.
