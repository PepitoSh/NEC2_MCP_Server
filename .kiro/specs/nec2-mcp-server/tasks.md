# Implementation Plan: NEC2 MCP Server

## Overview

This plan implements an MCP server wrapping NEC2 for antenna simulation. The server exposes four tools (`create_antenna_model`, `run_simulation`, `get_radiation_pattern`, `get_impedance`) over stdio transport using FastMCP and PyNEC. Implementation proceeds bottom-up: response utilities and state management first, then validation models, model manager, tool handlers, and finally integration wiring.

## Tasks

- [x] 1. Set up project structure and dependencies
  - [x] 1.1 Create project directory structure and configuration files
    - Create `src/nec2_mcp_server/` package directory with `__init__.py`
    - Create `tests/` directory with `conftest.py`
    - Create `pyproject.toml` with dependencies: `pynec`, `fastmcp`, `pydantic`
    - Add dev dependencies: `pytest`, `hypothesis`, `pytest-cov`
    - _Requirements: 5.1, 5.2, 5.3_

  - [x] 1.2 Create response envelope utilities (`src/nec2_mcp_server/response.py`)
    - Implement `success_response(data: dict) -> dict` returning `{"success": True, "data": data}`
    - Implement `error_response(message: str) -> dict` returning `{"success": False, "error": message}`
    - _Requirements: 6.8_

  - [x] 1.3 Create server state module (`src/nec2_mcp_server/state.py`)
    - Implement `ServerState` dataclass with `context`, `model_metadata`, and `simulation_results` fields
    - Implement `has_model()`, `has_results()`, `replace_model()`, `store_results()`, `clear_results()` methods
    - `replace_model()` must clear `simulation_results` when replacing an existing model
    - _Requirements: 5.5, 5.6, 5.7_

- [x] 2. Implement Pydantic validation models
  - [x] 2.1 Create wire and geometry validation models (`src/nec2_mcp_server/models.py`)
    - Implement `WireDefinition` with validators: all coordinates finite, segments 1–2000, radius positive and finite, non-zero wire length
    - Implement `ExcitationSource` with wire_index (int ≥ 0), segment_index (int ≥ 1), voltage_real/imag defaults
    - Implement `LoadingElement` with wire_index, segment_index, resistance/inductance/capacitance (allow zero and negative)
    - Implement `GroundModel` with type literal and conditional validators for "real" type (conductivity > 0, dielectric_constant ≥ 1.0)
    - _Requirements: 1.2, 1.4, 1.7, 1.8, 1.11_

  - [x] 2.2 Create antenna model input validation (`src/nec2_mcp_server/models.py`)
    - Implement `CreateAntennaModelInput` with wires (1–2000), sources (at least 1), optional loads, optional ground
    - Add cross-field validator: source/load wire_index < len(wires), segment_index ≤ wire's segments
    - _Requirements: 1.1, 1.3, 1.9, 1.10, 1.12_

  - [x] 2.3 Create frequency specification models (`src/nec2_mcp_server/models.py`)
    - Implement `FrequencySweep` with start_mhz, stop_mhz, step_mhz and validators (start ≤ stop, step > 0, ≤ 1000 points)
    - Implement `FrequencySpec` with exactly one of single_mhz, list_mhz (1–1000 entries, non-empty), or sweep
    - Add validators: all frequency values must be positive; empty frequency list rejected
    - _Requirements: 2.1, 2.2, 2.3, 2.5, 2.6, 2.7, 2.8_

  - [x] 2.4 Create radiation pattern and impedance input models (`src/nec2_mcp_server/models.py`)
    - Implement `AngularRange` with start_deg, stop_deg, step_deg (≥ 1.0) and bounds validation (azimuth 0–360, elevation 0–180)
    - Implement `GetRadiationPatternInput` with optional azimuth, elevation, frequency_mhz
    - Implement `GetImpedanceInput` with optional reference_impedance (must be positive if provided)
    - Add validator: total data points from angular ranges must not exceed 100,000
    - _Requirements: 3.2, 3.9, 4.2, 4.7_

  - [x]* 2.5 Write property tests for wire validation (Property 1)
    - **Property 1: Wire validation accepts valid and rejects invalid**
    - Use Hypothesis to generate valid wires (finite coords, segments 1–2000, positive radius, non-zero length) and invalid wires (infinite coords, zero segments, negative radius, zero-length)
    - Verify accept/reject behavior matches requirements
    - **Validates: Requirements 1.2, 1.8**

  - [x]* 2.6 Write property tests for reference validation (Property 2)
    - **Property 2: Reference validation for sources and loads**
    - Generate antenna models with N wires of varying segment counts, then generate source/load references both valid and invalid
    - Verify validation accepts valid references and rejects invalid ones with descriptive errors
    - **Validates: Requirements 1.3, 1.4, 1.10**

  - [x]* 2.7 Write property tests for ground validation (Property 4)
    - **Property 4: Real ground parameter validation**
    - Generate ground models with type "real" and varying conductivity/dielectric values
    - Verify acceptance when conductivity > 0 and dielectric ≥ 1.0, rejection otherwise
    - **Validates: Requirements 1.7, 1.11**

  - [x]* 2.8 Write property tests for frequency validation (Property 6)
    - **Property 6: Invalid frequencies are rejected**
    - Generate zero/negative frequencies, empty frequency lists, sweeps with start > stop, step ≤ 0, or > 1000 points
    - Verify all are rejected without executing the solver
    - **Validates: Requirements 2.2, 2.5, 2.6, 2.7, 2.8**

- [x] 3. Checkpoint - Ensure all validation tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. Implement model manager and simulation logic
  - [x] 4.1 Implement model creation in model manager (`src/nec2_mcp_server/model_manager.py`)
    - Implement `create_model(input: CreateAntennaModelInput, state: ServerState)` function
    - Create `nec_context`, call `get_geometry()`, add wires via `geo.wire()` with tag IDs
    - Call `geometry_complete()` with appropriate ground flag
    - Configure ground via `gn_card()` based on ground type (free_space, perfect, real)
    - Add excitation sources via `ex_card()` and loads via `ld_card()`
    - Store context and metadata in server state, clear previous results
    - _Requirements: 1.1, 1.3, 1.4, 1.5, 1.6, 1.7, 5.5, 5.6_

  - [x] 4.2 Implement simulation execution (`src/nec2_mcp_server/model_manager.py`)
    - Implement `run_simulation(freq_spec: FrequencySpec, state: ServerState)` function
    - Convert frequency spec to list of frequencies in MHz
    - For each frequency: configure `fr_card()`, execute solver, extract impedance via `get_input_parameters()`
    - Store `SimulationResults` in server state
    - Handle PyNEC exceptions and translate to error responses
    - _Requirements: 2.1, 2.2, 2.3, 2.9_

  - [x] 4.3 Implement radiation pattern extraction (`src/nec2_mcp_server/model_manager.py`)
    - Implement `get_radiation_pattern(input: GetRadiationPatternInput, state: ServerState)` function
    - Configure `rp_card()` with angular ranges (defaults: azimuth 0–360° step 5°, elevation 0–180° step 5°)
    - Extract gain data from PyNEC results for each angle combination
    - Compute max gain value and direction
    - Compute front-to-back ratio when gain difference ≥ 3 dB at 180° opposite azimuth
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.7_

  - [x] 4.4 Implement impedance and SWR calculations (`src/nec2_mcp_server/model_manager.py`)
    - Implement `get_impedance(input: GetImpedanceInput, state: ServerState)` function
    - Calculate SWR for each frequency: Γ = (Z - Z₀) / (Z + Z₀), SWR = (1 + |Γ|) / (1 - |Γ|)
    - Default reference impedance to 50 ohms if not specified
    - Identify frequency with minimum SWR
    - Compute 2:1 SWR bandwidth via interpolation when conditions are met
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_

  - [x]* 4.5 Write property tests for frequency spec point generation (Property 5)
    - **Property 5: Frequency specification produces correct simulation points**
    - Generate valid frequency specs (single, list, sweep) and verify the produced frequency list matches expected values
    - For sweeps, verify frequencies are {start, start+s, start+2s, ...} up to and including stop
    - **Validates: Requirements 2.1, 2.2, 2.3**

  - [x]* 4.6 Write property tests for SWR calculation (Property 10)
    - **Property 10: SWR calculation correctness**
    - Generate random R (positive), X (any), Z₀ (positive) values
    - Verify SWR = (1 + |Γ|) / (1 - |Γ|) where Γ = (Z - Z₀) / (Z + Z₀)
    - Verify SWR is always ≥ 1.0
    - **Validates: Requirements 4.2**

  - [x]* 4.7 Write property tests for minimum SWR identification (Property 11)
    - **Property 11: Minimum SWR frequency correctly identified**
    - Generate lists of impedance results across multiple frequencies
    - Verify the reported min-SWR frequency has the smallest SWR value
    - **Validates: Requirements 4.4**

  - [x]* 4.8 Write property tests for 2:1 SWR bandwidth (Property 12)
    - **Property 12: 2:1 SWR bandwidth interpolation**
    - Generate SWR curves where at least two frequencies have SWR ≤ 2.0 and SWR > 2.0 at boundaries
    - Verify interpolated bounds satisfy lower_mhz < upper_mhz and bracket the SWR ≤ 2.0 region
    - **Validates: Requirements 4.5**

- [x] 5. Checkpoint - Ensure model manager tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. Implement radiation pattern and state machine properties
  - [x] 6.1 Create internal domain dataclasses (`src/nec2_mcp_server/models.py`)
    - Implement `ModelMetadata`, `SimulationResults`, `ImpedancePoint`, `RadiationPatternPoint`, `RadiationPatternData` dataclasses
    - These are used internally by model_manager and state modules
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_

  - [x]* 6.2 Write property tests for angular range correctness (Property 7)
    - **Property 7: Angular range produces correct angle combinations**
    - Generate valid angular ranges and verify output contains exactly one point per (azimuth, elevation) combination
    - Verify total count equals ceil((az_stop - az_start)/az_step + 1) × ceil((el_stop - el_start)/el_step + 1)
    - **Validates: Requirements 3.2**

  - [x]* 6.3 Write property tests for max gain identification (Property 8)
    - **Property 8: Maximum gain correctly identified**
    - Generate radiation pattern arrays with known max values
    - Verify reported max gain equals the largest gain_dbi and direction matches
    - **Validates: Requirements 3.4**

  - [x]* 6.4 Write property tests for front-to-back ratio (Property 9)
    - **Property 9: Front-to-back ratio conditional inclusion**
    - Generate patterns with varying gain differences at 180° opposite azimuth
    - Verify F/B ratio included when difference ≥ 3 dB, absent when < 3 dB
    - **Validates: Requirements 3.5**

  - [x]* 6.5 Write property tests for state machine (Property 13)
    - **Property 13: Model lifecycle state machine**
    - Generate random sequences of tool calls (create, simulate, query, replace)
    - Verify results are discarded on model replacement and errors returned when querying without simulation
    - Verify simulation results are preserved when no model replacement occurs
    - **Validates: Requirements 5.5, 5.6, 5.7**

- [x] 7. Implement tool handlers and server entry point
  - [x] 7.1 Implement tool handler functions (`src/nec2_mcp_server/tools.py`)
    - Implement `create_antenna_model` handler: validate input → call model_manager.create_model → return success/error response
    - Implement `run_simulation` handler: check state has model → validate freq spec → call model_manager.run_simulation → return response
    - Implement `get_radiation_pattern` handler: check state has results → validate input → call model_manager.get_radiation_pattern → format response
    - Implement `get_impedance` handler: check state has results → validate input → call model_manager.get_impedance → format response
    - All handlers use try/except to catch Pydantic ValidationError and PyNEC exceptions, returning error_response
    - _Requirements: 1.1–1.12, 2.1–2.9, 3.1–3.9, 4.1–4.7, 5.7, 6.7, 6.8_

  - [x] 7.2 Implement server entry point (`src/nec2_mcp_server/server.py`)
    - Create `FastMCP(name="nec2-antenna-sim")` instance
    - Register all four tools with `@mcp.tool` decorators and JSON Schema parameter definitions
    - Add startup check: attempt `import PyNEC`, write error to stderr and `sys.exit(1)` if import fails
    - Instantiate global `ServerState` instance
    - Add `if __name__ == "__main__": mcp.run()` for stdio transport
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

  - [x]* 7.3 Write property tests for response envelope (Property 14)
    - **Property 14: Response envelope structure**
    - Call tools with various valid and invalid inputs
    - Verify every response has "success" boolean, "data" on success, "error" string on failure
    - **Validates: Requirements 6.8**

  - [x]* 7.4 Write property tests for output schema conformance (Property 15)
    - **Property 15: Output schema conformance**
    - Verify radiation pattern entries have azimuth_deg, elevation_deg, gain_dbi (all float)
    - Verify impedance entries have frequency_mhz, resistance_ohms, reactance_ohms, swr (float ≥ 1.0)
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**

- [x] 8. Checkpoint - Ensure all unit and property tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 9. Integration testing and final wiring
  - [x] 9.1 Create shared test fixtures (`tests/conftest.py`)
    - Create Hypothesis profiles (ci: 200 examples, dev: 50 examples, default: 100)
    - Create fixtures for common antenna models: half-wave dipole at 146 MHz, quarter-wave monopole
    - Create fixture for initialized ServerState with a pre-built model
    - _Requirements: all_

  - [x]* 9.2 Write integration tests (`tests/test_integration.py`)
    - Test end-to-end flow: create dipole model → run simulation → get radiation pattern → get impedance
    - Verify dipole produces expected gain (~2.15 dBi) and impedance (~73 ohms) at resonance
    - Test model replacement flow: create model A → simulate → create model B → verify old results discarded
    - Test multi-frequency sweep and verify all frequencies present in results
    - _Requirements: 1.1–1.12, 2.1–2.9, 3.1–3.9, 4.1–4.7, 5.5–5.7_

  - [x]* 9.3 Write property test for model creation preserves wires (Property 3)
    - **Property 3: Model creation preserves all wires**
    - Generate valid lists of 1–2000 wire definitions, create model, verify wire count and parameters match
    - Requires real PyNEC context (integration-level property test)
    - **Validates: Requirements 1.1**

- [x] 10. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties from the design document
- Unit tests validate specific examples and edge cases
- The implementation language is Python, using PyNEC, FastMCP, and Pydantic
- All property tests use the Hypothesis library with a minimum of 100 examples per property
- Test files are organized by concern as specified in the design: `test_validation.py`, `test_swr_math.py`, `test_radiation_pattern.py`, `test_state_machine.py`, `test_response_format.py`, `test_frequency_spec.py`, `test_integration.py`, `conftest.py`

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "1.3"] },
    { "id": 2, "tasks": ["2.1", "2.3", "2.4", "6.1"] },
    { "id": 3, "tasks": ["2.2"] },
    { "id": 4, "tasks": ["2.5", "2.6", "2.7", "2.8"] },
    { "id": 5, "tasks": ["4.1", "4.4"] },
    { "id": 6, "tasks": ["4.2", "4.3", "4.5", "4.6", "4.7", "4.8"] },
    { "id": 7, "tasks": ["6.2", "6.3", "6.4", "6.5"] },
    { "id": 8, "tasks": ["7.1"] },
    { "id": 9, "tasks": ["7.2"] },
    { "id": 10, "tasks": ["7.3", "7.4", "9.1"] },
    { "id": 11, "tasks": ["9.2", "9.3"] }
  ]
}
```
