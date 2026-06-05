# Implementation Plan: Analysis & Visualization (Phase 2)

## Overview

This plan implements the Phase 2 analysis and visualization layer for the NEC2 MCP server. It adds five new MCP tools (`get_beamwidth`, `plot_impedance`, `plot_radiation_pattern`, `plot_geometry`, `optimize_antenna`), a `PlotRenderer` abstraction with concrete matplotlib and Plotly backends, a renderer factory, a watermark configuration system, a beamwidth calculator, and a single-parameter optimizer engine. All code is Python, using Pydantic for validation, matplotlib for 2D rendering, Plotly for 3D rendering, and Hypothesis for property-based testing.

## Tasks

- [x] 1. Set up project structure, dependencies, and core interfaces
  - [x] 1.1 Create the `renderers/` package with module stubs and install dependencies
    - Create `src/nec2_mcp_server/renderers/__init__.py`, `protocol.py`, `matplotlib_renderer.py`, `plotly_renderer.py`, `watermark.py`
    - Create `src/nec2_mcp_server/beamwidth.py` and `src/nec2_mcp_server/optimizer.py`
    - Add `matplotlib>=3.7` and `plotly>=5.15` to project dependencies (pyproject.toml or requirements)
    - _Requirements: 5.1, 5.4, 5.5_

  - [x] 1.2 Define the PlotRenderer Protocol and data classes
    - Implement `PlotResult2D` and `PlotResult3D` dataclasses in `renderers/protocol.py`
    - Define the `PlotRenderer` Protocol with all six render methods (swr, smith, impedance, polar, rectangular, 3d_surface), each accepting an optional `WatermarkConfig` parameter
    - Mark protocol as `@runtime_checkable`
    - _Requirements: 5.1, 5.2, 5.3, 8.9_

  - [x] 1.3 Implement WatermarkConfig dataclass and validation
    - Implement `WatermarkConfig` in `renderers/watermark.py` with fields: `text`, `image_base64`, `opacity`, `position`, `font_size_px`
    - Add validation: exactly one of `text` or `image_base64` must be set; opacity in [0.05, 0.5]; position in allowed enum values
    - _Requirements: 8.1, 8.2, 8.3, 8.4_

  - [x] 1.4 Implement the Renderer Factory
    - Implement `register_renderer()` and `get_renderer()` in `renderers/__init__.py`
    - Register `MatplotlibRenderer` for `swr_vs_freq`, `smith_chart`, `z_vs_freq`, `polar`, `rectangular`
    - Register `PlotlyRenderer` for `3d_surface`
    - Raise `ValueError` for unregistered plot types
    - _Requirements: 5.6, 5.10_

  - [x] 1.5 Add new Pydantic input models to `models.py`
    - Implement `GetBeamwidthInput`, `PlotImpedanceInput`, `PlotRadiationPatternInput`, `OptimizeAntennaParameterSpec`, `OptimizeAntennaTargetSpec`, `OptimizeAntennaInput` with all validators per design
    - Validate: `threshold_db` (0, 40], `plane` in {"E", "H", "both"}, `plot_type` enums, `format` in {"svg", "png"}, `reference_impedance` positive, `bounds[0] < bounds[1]`, `max_iterations` in [1, 500], metric-specific threshold rules, conditional `target_real`/`target_imag` for `target_impedance`
    - _Requirements: 1.3, 1.10, 1.11, 1.12, 2.1, 2.3, 2.4, 3.1, 3.4, 6.2, 6.3, 6.4, 6.5, 7.1, 7.2, 7.3, 7.4, 7.7, 7.8_

- [x] 2. Implement beamwidth calculation
  - [x] 2.1 Implement the beamwidth computation module
    - Write `compute_beamwidth()` in `beamwidth.py` as a pure function
    - Algorithm: find peak gain, walk left/right from peak to find threshold crossings, interpolate linearly between adjacent samples
    - Handle edge cases: insufficient resolution (return angular step + warning), no identifiable main lobe (raise ValueError)
    - _Requirements: 1.1, 1.4, 1.7, 1.9_

  - [x] 2.2 Write property test for beamwidth computation correctness
    - **Property 1: Beamwidth Computation Correctness**
    - **Validates: Requirements 1.1, 1.7**

  - [x] 2.3 Write property test for beamwidth input validation
    - **Property 2: Beamwidth Input Validation**
    - **Validates: Requirements 1.3, 1.10, 1.11**

  - [x] 2.4 Implement `get_beamwidth` tool handler in `tools.py`
    - Add handler that validates input via Pydantic, checks preconditions (simulation results exist, radiation pattern data exists for requested frequency), extracts E/H plane cuts, calls `compute_beamwidth`, assembles response
    - Support `plane="both"` returning both E and H results in one response
    - _Requirements: 1.1, 1.2, 1.4, 1.5, 1.6, 1.8, 1.9, 1.12_

  - [x] 2.5 Write property test for frequency auto-selection
    - **Property 3: Frequency Auto-Selection**
    - **Validates: Requirements 3.3, 4.6, 1.6**

  - [x] 2.6 Register `get_beamwidth` as an MCP tool in `server.py`
    - Register with parameters: `frequency_mhz` (required), `plane` (optional, default "both"), `threshold_db` (optional, default 3.0)
    - _Requirements: 7.1_

- [x] 3. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. Implement 2D plot renderers (MatplotlibRenderer)
  - [x] 4.1 Implement SWR plot rendering in MatplotlibRenderer
    - Implement `render_swr_plot()`: linear Y-axis (SWR starting at 1.0), linear X-axis (frequency MHz), markers at min SWR and 2:1 bandwidth edges
    - Support SVG and PNG output formats
    - Apply watermark if configured
    - _Requirements: 2.5, 2.6, 5.4, 8.1_

  - [x] 4.2 Implement Smith chart rendering in MatplotlibRenderer
    - Implement `render_smith_chart()`: normalize impedance to reference, draw constant-R and constant-X circles, plot impedance locus in frequency order
    - Support SVG and PNG output formats
    - Apply watermark if configured
    - _Requirements: 2.7, 5.4, 8.1_

  - [x] 4.3 Implement impedance plot rendering in MatplotlibRenderer
    - Implement `render_impedance_plot()`: linear Y-axis (ohms), linear X-axis (frequency MHz), separate R and X traces with distinct line styles distinguishable in grayscale, legend
    - Support SVG and PNG output formats
    - Apply watermark if configured
    - _Requirements: 2.8, 5.4, 8.1_

  - [x] 4.4 Implement polar radiation pattern rendering in MatplotlibRenderer
    - Implement `render_polar_pattern()`: linear-in-dB radial scale, angular axis for cut angle, max gain at top, radial axis from peak down to at least 40 dB below peak
    - Support single trace or dual trace (both planes) with legend
    - Apply watermark if configured
    - _Requirements: 3.5, 3.7, 5.4, 8.1_

  - [x] 4.5 Implement rectangular radiation pattern rendering in MatplotlibRenderer
    - Implement `render_rectangular_pattern()`: linear-in-dB Y-axis (gain dBi), linear X-axis (angle 0-360 degrees), axis labels, grid lines
    - Support single trace or dual trace with legend
    - Apply watermark if configured
    - _Requirements: 3.6, 3.7, 5.4, 8.1_

  - [x] 4.6 Write property tests for 2D plot response structure
    - **Property 4: 2D Plot Response Structure**
    - **Validates: Requirements 2.5, 3.8, 7.9**

  - [x] 4.7 Write property test for polar plot 40 dB minimum dynamic range
    - **Property 6: Polar Plot 40 dB Minimum Dynamic Range**
    - **Validates: Requirements 3.5**

  - [x] 4.8 Write property test for 2D plot dimensions bounded
    - **Property 12: 2D Plot Dimensions Bounded**
    - **Validates: Requirements 5.2**

- [x] 5. Implement 3D surface renderer (PlotlyRenderer)
  - [x] 5.1 Implement 3D surface rendering in PlotlyRenderer
    - Implement `render_3d_surface()`: convert dBi to linear power gain (10^(dBi/10)), normalize to peak (max radius = 1.0, min radius = 0.01), color surface by gain dBi with colorbar
    - Generate self-contained HTML with embedded Plotly.js (no external CDN)
    - Include labeled X, Y, Z axes and interactive camera (rotation, zoom, pan)
    - Apply watermark as fixed-position HTML overlay if configured
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.10, 5.5, 8.10_

  - [x] 5.2 Write property test for dBi to linear power gain conversion
    - **Property 7: dBi to Linear Power Gain Conversion**
    - **Validates: Requirements 4.2**

  - [x] 5.3 Write property test for self-contained 3D HTML
    - **Property 8: Self-Contained 3D HTML**
    - **Validates: Requirements 4.4**

  - [x] 5.4 Write property test for minimum pattern points for 3D
    - **Property 9: Minimum Pattern Points for 3D**
    - **Validates: Requirements 4.11**

  - [x] 5.5 Write property test for 3D plot response structure
    - **Property 5: 3D Plot Response Structure**
    - **Validates: Requirements 4.5, 5.3, 7.10**

- [x] 6. Implement plot tool handlers
  - [x] 6.1 Implement `plot_impedance` tool handler in `tools.py`
    - Validate input via Pydantic, check preconditions (simulation results exist, ≥2 frequency points)
    - Extract frequencies, SWR values, resistances, reactances from simulation state
    - Call renderer factory to get renderer, invoke appropriate render method, return base64-encoded response
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.9, 2.10, 2.11, 7.2, 7.5, 7.6, 7.9_

  - [x] 6.2 Implement `plot_radiation_pattern` tool handler in `tools.py`
    - Validate input, check preconditions, handle frequency auto-selection logic
    - For 2D (polar/rectangular): extract E/H plane cuts, call renderer, return base64 response
    - For 3D: validate rectangular grid (≥4 theta × ≥4 phi), build gain grid, call ThreeD_Renderer, return HTML response
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.8, 3.9, 3.10, 3.11, 3.12, 4.1, 4.5, 4.6, 4.7, 4.8, 4.9, 4.11, 7.3, 7.9, 7.10_

  - [x] 6.3 Register `plot_impedance` and `plot_radiation_pattern` as MCP tools in `server.py`
    - Register `plot_impedance` with parameters: `plot_type` (required), `format` (optional), `reference_impedance` (optional)
    - Register `plot_radiation_pattern` with parameters: `plot_type` (required), `frequency_mhz` (optional), `plane` (optional), `format` (optional)
    - _Requirements: 7.2, 7.3_

- [x] 7. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Implement the optimizer engine
  - [x] 8.1 Implement golden section search in `optimizer.py`
    - Write `golden_section_search()` function: contracts interval by golden ratio each iteration, stops when `(b - a) < tolerance` or `max_iterations` reached
    - Track best value found, record warnings for failed evaluations
    - Return `OptimizationResult` with `optimal_value`, `achieved_metric`, `iterations`, `converged`, `warnings`
    - _Requirements: 6.6, 6.7, 6.8_

  - [x] 8.2 Write property test for optimizer convergence
    - **Property 13: Optimizer Convergence**
    - **Validates: Requirements 6.1, 6.7, 6.13**

  - [x] 8.3 Write property test for optimizer input validation
    - **Property 14: Optimizer Input Validation**
    - **Validates: Requirements 6.2, 6.4, 6.5, 6.10, 6.11**

  - [x] 8.4 Write property test for impedance distance metric
    - **Property 15: Impedance Distance Metric**
    - **Validates: Requirements 6.3**

  - [x] 8.5 Write property test for optimizer non-convergence returns best
    - **Property 16: Optimizer Non-Convergence Returns Best**
    - **Validates: Requirements 6.8**

  - [x] 8.6 Write property test for optimizer penalty values on failure
    - **Property 17: Optimizer Penalty Values on Failure**
    - **Validates: Requirements 6.12**

  - [x] 8.7 Write property test for optimizer goal satisfaction
    - **Property 18: Optimizer Goal Satisfaction**
    - **Validates: Requirements 6.3, 6.7**

- [x] 9. Implement optimizer tool handler and orchestration
  - [x] 9.1 Implement optimizer orchestration in `model_manager.py`
    - Implement `optimize_antenna()` method: validate wire_index, build objective function (modify wire → rebuild context → simulate → evaluate metric), call `golden_section_search`, set model to optimal state
    - Implement objective function factories for `min_swr`, `max_gain`, `target_impedance` with correct penalty values (999.0, -999.0 for negated gain, 999999.0)
    - Compute `goal_satisfied` from threshold comparison (or `None` if no threshold)
    - Handle all-simulations-failed case (return error)
    - _Requirements: 6.1, 6.3, 6.7, 6.8, 6.9, 6.10, 6.12, 6.13, 6.14_

  - [x] 9.2 Implement `optimize_antenna` tool handler in `tools.py`
    - Validate input via Pydantic, check preconditions (model exists), delegate to model_manager, return response envelope
    - _Requirements: 6.1, 6.9, 7.4, 7.5, 7.6, 7.12_

  - [x] 9.3 Register `optimize_antenna` as an MCP tool in `server.py`
    - Register with parameters: `parameter` (required object), `target` (required object), `tolerance` (optional), `max_iterations` (optional)
    - _Requirements: 7.4_

- [x] 10. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 11. Implement renderer protocol tests and watermark tests
  - [x] 11.1 Write property test for renderer factory correctness
    - **Property 10: Renderer Factory Correctness**
    - **Validates: Requirements 5.6, 5.10**

  - [x] 11.2 Write property test for renderer statelessness
    - **Property 11: Renderer Statelessness**
    - **Validates: Requirements 5.7**

  - [x] 11.3 Write property test for watermark presence controlled by configuration
    - **Property 19: Watermark Presence Controlled by Configuration**
    - **Validates: Requirements 8.1, 8.8**

  - [x] 11.4 Write property test for watermark text XOR image
    - **Property 20: Watermark Text XOR Image**
    - **Validates: Requirements 8.2**

  - [x] 11.5 Write property test for watermark opacity validation
    - **Property 21: Watermark Opacity Validation**
    - **Validates: Requirements 8.3**

  - [x] 11.6 Write property test for watermark image scaling
    - **Property 22: Watermark Image Scaling**
    - **Validates: Requirements 8.6**

  - [x] 11.7 Write property test for 3D watermark as fixed overlay
    - **Property 23: 3D Watermark as Fixed Overlay**
    - **Validates: Requirements 8.10**

- [x] 12. Integration wiring and server configuration
  - [x] 12.1 Wire watermark configuration into server startup
    - Add watermark configuration parameter to FastMCP server constructor (environment variable or init argument)
    - Validate watermark config at startup, pass to tool handlers as context
    - _Requirements: 8.7, 8.8_

  - [x] 12.2 Ensure all tool handlers pass watermark config to renderers
    - Update `plot_impedance`, `plot_radiation_pattern` handlers to pass `WatermarkConfig` (or None) to renderer calls
    - _Requirements: 8.9_

  - [x] 12.3 Add error handling wrappers for renderer exceptions
    - Wrap all renderer calls in try/except, return `error_response` with plot type and failure detail on exception
    - Ensure server process continues running after rendering failures
    - _Requirements: 5.9_

  - [x] 12.4 Write integration tests for end-to-end tool flows
    - Test `get_beamwidth` with real simulation data
    - Test `plot_impedance` produces valid base64 SVG/PNG
    - Test `plot_radiation_pattern` for polar, rectangular, and 3D
    - Test `optimize_antenna` with a simple dipole optimization
    - _Requirements: 7.5, 7.6, 7.9, 7.10, 7.11, 7.12_

- [x] 13. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 14. Implement antenna geometry visualization
  - [x] 14.1 Register `"geometry"` plot type in renderer factory
    - Add `register_renderer("geometry", _PlotlyRenderer)` in `renderers/__init__.py`
    - _Requirements: 9.10_

  - [x] 14.2 Implement `render_geometry` method in PlotlyRenderer
    - Render each wire as a Scatter3d trace (mode="lines") connecting (x1,y1,z1) to (x2,y2,z2)
    - Render feed point markers as Scatter3d (mode="markers") at computed segment positions
    - Render semi-transparent Surface at z=0 for "perfect" or "real" ground
    - Include labeled X, Y, Z axes with tick marks in meters
    - Generate self-contained HTML with embedded Plotly.js (no CDN)
    - Apply watermark as fixed-position HTML overlay if configured
    - _Requirements: 9.2, 9.3, 9.4, 9.5, 9.6, 9.9_

  - [x] 14.3 Add `PlotGeometryInput` Pydantic model (no required params)
    - Trivial model — tool requires no parameters, operates on current model state
    - _Requirements: 9.11_

  - [x] 14.4 Implement `plot_geometry` tool handler in `tools.py`
    - Check precondition: model must exist
    - Extract wire data, source locations, ground type from state
    - Compute feed point 3D positions from wire geometry and segment indices
    - Call renderer factory for "geometry" plot type
    - Pass watermark config, return HTML response envelope
    - _Requirements: 9.1, 9.6, 9.7, 9.8, 9.10_

  - [x] 14.5 Register `plot_geometry` as an MCP tool in `server.py`
    - Register with no required parameters
    - _Requirements: 9.11_

  - [x] 14.6 Write property test for geometry wire fidelity
    - **Property 24: Geometry Visualization Wire Fidelity**
    - **Validates: Requirements 9.2, 9.3, 9.5**

  - [x] 14.7 Write integration test for geometry visualization
    - Test with a multi-wire model (e.g., 3-element Yagi)
    - Verify HTML output is self-contained (no CDN references)
    - Verify feed point markers present
    - Verify ground plane present/absent based on ground type
    - _Requirements: 9.1, 9.2, 9.3, 9.5, 9.6_

- [x] 15. Final checkpoint - Ensure all tests pass including geometry
  - 658 tests passing (14 new geometry tests + 644 existing).

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties from the design document (23 properties total)
- Unit tests validate specific examples and edge cases
- The design uses Python throughout — no language selection needed
- The tool layer NEVER imports matplotlib or plotly directly; all rendering goes through the PlotRenderer protocol and factory
- The optimizer uses no external optimization libraries (no scipy) — golden section search is implemented from scratch

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2", "1.3"] },
    { "id": 1, "tasks": ["1.4", "1.5"] },
    { "id": 2, "tasks": ["2.1", "4.1", "4.2", "4.3", "4.4", "4.5", "8.1"] },
    { "id": 3, "tasks": ["2.2", "2.3", "2.4", "4.6", "4.7", "4.8", "5.1", "8.2", "8.3", "8.4", "8.5", "8.6", "8.7"] },
    { "id": 4, "tasks": ["2.5", "2.6", "5.2", "5.3", "5.4", "5.5", "6.1", "6.2", "9.1"] },
    { "id": 5, "tasks": ["6.3", "9.2", "11.1", "11.2", "11.3", "11.4", "11.5", "11.6", "11.7"] },
    { "id": 6, "tasks": ["9.3", "12.1"] },
    { "id": 7, "tasks": ["12.2", "12.3"] },
    { "id": 8, "tasks": ["12.4"] },
    { "id": 9, "tasks": ["14.1", "14.2", "14.3"] },
    { "id": 10, "tasks": ["14.4", "14.5", "14.6", "14.7"] }
  ]
}
```
