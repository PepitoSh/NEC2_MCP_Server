# Requirements Document

## Introduction

A Pythonic library API (`api.py`) wrapping the NEC2 MCP Server's internal `model_manager` functions. The library exposes a `Simulator` class importable as `from nec2_mcp_server import Simulator` that provides typed function signatures, dataclass results, exception-based error handling, and per-instance state isolation — enabling multiple concurrent Simulator instances without conflicting.

## Glossary

- **Simulator**: The primary class exposed by the library API; encapsulates a single antenna model and its simulation state.
- **ServerState**: The internal dataclass (`state.py`) holding PyNEC context, model metadata, and simulation results.
- **model_manager**: The existing module (`model_manager.py`) containing core NEC2 logic that the Simulator calls directly.
- **Wire**: A straight conducting element defined by start/end 3D coordinates, segment count, and radius.
- **Source**: A voltage excitation applied to a specific segment on a wire.
- **Load**: A series RLC impedance applied to a specific segment on a wire.
- **Ground**: The ground plane configuration (free space, perfect, or real with conductivity/permittivity).
- **FrequencySpec**: Internal Pydantic model accepting `single_mhz`, `list_mhz`, or `sweep`.
- **ImpedanceResult**: A dataclass containing impedance data, SWR values, and bandwidth information.
- **PatternResult**: A dataclass containing radiation pattern data with gain, direction, and front-to-back ratio.
- **BeamwidthResult**: A dataclass containing beamwidth measurements for E-plane and/or H-plane.
- **OptimizationResult**: A dataclass containing the outcome of a single-parameter antenna optimization.
- **SimulationError**: Exception raised when the NEC2 solver encounters an error during execution.
- **ModelError**: Exception raised when an operation requires a model or results that do not exist.
- **ValidationError**: Exception raised when input parameters fail validation.

## Requirements

### Requirement 1: Simulator Instantiation and State Isolation

**User Story:** As a Python developer, I want to create multiple independent Simulator instances, so that I can run concurrent antenna simulations without state conflicts.

#### Acceptance Criteria

1. THE Simulator SHALL be instantiable with no required arguments via `Simulator()`
2. WHEN a Simulator is instantiated, THE Simulator SHALL create its own private ServerState instance
3. THE Simulator SHALL NOT read from or write to any module-level singleton state (tools._state, tools._watermark_config)
4. WHEN two Simulator instances exist simultaneously, THE first Simulator SHALL operate independently of the second Simulator with no shared mutable state
5. THE `nec2_mcp_server` package SHALL export the Simulator class via `from nec2_mcp_server import Simulator`
6. A single Simulator instance is NOT guaranteed thread-safe; callers needing thread safety must protect access externally

### Requirement 2: Typed Model Creation

**User Story:** As a Python developer, I want to create antenna models using explicit typed parameters, so that I get IDE autocompletion and type-checking support.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `create_model` method with explicit parameters: `wires` (list of dicts), `sources` (list of dicts), `loads` (optional list of dicts), and `ground` (optional dict)
2. WHEN `create_model` is called with valid parameters, THE Simulator SHALL store the model in its private state and return a `ModelInfo` dataclass containing wire_count, source_count, load_count, ground_type, and total_segments
3. WHEN `create_model` is called with invalid parameters, THE Simulator SHALL raise a `ValidationError` with a descriptive message
4. WHEN `create_model` is called and a model already exists, THE Simulator SHALL replace the existing model and discard previous simulation results
5. THE Simulator SHALL reuse existing Pydantic validation models from `models.py` (CreateAntennaModelInput) for input validation

### Requirement 3: Typed Simulation Execution

**User Story:** As a Python developer, I want to run simulations with clear frequency parameters, so that I can easily specify single frequencies, frequency lists, or sweeps.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `run_simulation` method accepting keyword-only arguments: `frequency_mhz` (single float), `frequencies_mhz` (list of floats), or `sweep` (dict with start_mhz, stop_mhz, step_mhz). Exactly one must be provided.
2. THE Simulator SHALL map `frequency_mhz` → `single_mhz`, `frequencies_mhz` → `list_mhz`, and `sweep` → `sweep` when constructing the internal FrequencySpec
3. WHEN `run_simulation` is called with valid frequency parameters, THE Simulator SHALL execute the NEC2 solver and return a `SimulationResult` dataclass containing frequency_count, frequencies_mhz, and impedance data as a list of `ImpedancePoint` dataclasses
4. WHEN `run_simulation` is called without a model, THE Simulator SHALL raise a `ModelError` indicating no model exists
5. WHEN `run_simulation` is called with invalid frequency parameters (zero provided, more than one provided, negative values, etc.), THE Simulator SHALL raise a `ValidationError`
6. IF the NEC2 solver encounters an internal error, THEN THE Simulator SHALL raise a `SimulationError` with the solver error message

### Requirement 4: Typed Impedance Retrieval

**User Story:** As a Python developer, I want to retrieve impedance and SWR data as structured Python objects, so that I can analyze antenna performance programmatically.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `get_impedance` method with an optional `reference_impedance` parameter (default 50.0 ohms)
2. WHEN `get_impedance` is called after a successful simulation, THE Simulator SHALL return an `ImpedanceResult` dataclass containing: reference_impedance_ohms, impedance_points (list of ImpedancePoint with frequency_mhz, resistance_ohms, reactance_ohms, swr), min_swr, min_swr_frequency_mhz, and bandwidth_2to1_mhz (optional tuple of lower and upper frequency, None if not determinable)
3. WHEN `get_impedance` is called without simulation results, THE Simulator SHALL raise a `ModelError`
4. WHEN `get_impedance` is called with a non-positive reference_impedance, THE Simulator SHALL raise a `ValidationError`

### Requirement 5: Typed Radiation Pattern Retrieval

**User Story:** As a Python developer, I want to retrieve radiation pattern data as structured objects, so that I can process antenna gain data in my analysis scripts.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `get_radiation_pattern` method with optional keyword-only parameters: `azimuth` (dict with start_deg, stop_deg, step_deg), `elevation` (dict with start_deg, stop_deg, step_deg), and `frequency_mhz` (float)
2. WHEN `get_radiation_pattern` is called after a simulation, THE Simulator SHALL return a `PatternResult` dataclass containing: frequency_mhz, points (list of PatternPoint with azimuth_deg, elevation_deg, gain_dbi), max_gain_dbi, max_gain_azimuth_deg, max_gain_elevation_deg, and front_to_back_ratio_db (None if not applicable)
3. WHEN `get_radiation_pattern` is called without simulation results, THE Simulator SHALL raise a `ModelError`
4. WHEN `get_radiation_pattern` is called with invalid angular ranges, THE Simulator SHALL raise a `ValidationError`

### Requirement 6: Typed Beamwidth Computation

**User Story:** As a Python developer, I want to compute beamwidth from existing pattern data, so that I can characterize antenna directivity.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `get_beamwidth` method with optional keyword-only parameters: `frequency_mhz` (float), `plane` (literal "E", "H", or "both", default "both"), and `threshold_db` (float, default 3.0)
2. WHEN `get_beamwidth` is called with available pattern data, THE Simulator SHALL return a `BeamwidthResult` dataclass containing: frequency_mhz, and e_plane/h_plane sub-results (each a `PlaneBeamwidth` with beamwidth_deg, beam_center_deg, directivity_dbi, and warnings list)
3. WHEN `get_beamwidth` is called without radiation pattern data, THE Simulator SHALL raise a `ModelError` indicating pattern data must be generated first
4. WHEN multiple frequencies have pattern data and frequency_mhz is not specified, THE Simulator SHALL raise a `ValidationError` listing available frequencies
5. THE Simulator SHALL call `beamwidth.compute_beamwidth()` directly with extracted plane data, NOT call `tools.get_beamwidth()`

### Requirement 7: Model Serialization (Save)

**User Story:** As a Python developer, I want to save antenna models in standard formats, so that I can persist designs or export to external tools.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `save_model` method with parameter `format` (literal "native" or "nec"), optional keyword `metadata` (dict with name, description, tags — required on first native save unless metadata was loaded), and optional keyword `comments` (list of strings for nec format)
2. WHEN `save_model` is called with format "native", THE Simulator SHALL return the serialized JSON string
3. WHEN `save_model` is called with format "nec", THE Simulator SHALL return the NEC2 card deck string
4. WHEN `save_model` is called without a model, THE Simulator SHALL raise a `ModelError`
5. WHEN native format is requested and no metadata has been set (via metadata param or via prior native load), THE Simulator SHALL raise a `ValidationError` indicating metadata is required

### Requirement 8: Model Deserialization (Load)

**User Story:** As a Python developer, I want to load antenna models from standard formats, so that I can restore previously saved designs.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `load_model` method with parameters `format` (literal "native" or "nec") and `content` (string)
2. WHEN `load_model` is called with valid content, THE Simulator SHALL parse the content, replace the current model, and return a `ModelInfo` dataclass
3. WHEN `load_model` is called with format "native" and content exceeds 5,000,000 characters, THE Simulator SHALL raise a `ValidationError`
4. WHEN `load_model` is called with format "nec" and content exceeds 1,000,000 characters, THE Simulator SHALL raise a `ValidationError`
5. WHEN `load_model` is called with invalid or malformed content, THE Simulator SHALL raise a `ValidationError` with a descriptive parse error message
6. FOR format "native", simulation results stored in the JSON SHALL be restored. FOR format "nec", previous simulation results SHALL be discarded.
7. IF load_model fails to parse, THE Simulator SHALL preserve the previous model state (no partial replacement)
8. FOR ALL valid native JSON strings, loading then saving in native format SHALL produce a semantically equivalent JSON structure (round-trip property)

### Requirement 9: Impedance Plot Generation

**User Story:** As a Python developer, I want to generate impedance plots and receive raw image bytes, so that I can embed plots in reports or save to files directly.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `plot_impedance` method with parameters: `plot_type` (literal "swr_vs_freq", "smith_chart", or "z_vs_freq"), optional keyword `format` (literal "svg" or "png", default "svg"), optional keyword `reference_impedance` (float, default 50.0), optional keyword `width` (int, default 800, range 100–2000), optional keyword `height` (int, default 600, range 100–2000)
2. WHEN `plot_impedance` is called with valid parameters after simulation, THE Simulator SHALL return raw image bytes (not base64-encoded) by calling renderers directly via `get_renderer()` and returning `PlotResult2D.image_bytes`
3. WHEN `plot_impedance` is called without simulation results, THE Simulator SHALL raise a `ModelError`
4. WHEN simulation results contain fewer than 2 frequency points, THE Simulator SHALL raise a `ModelError` indicating insufficient data for plotting
5. THE Simulator SHALL NOT apply watermarks; watermarks are an MCP-server concern only

### Requirement 10: Radiation Pattern Plot Generation

**User Story:** As a Python developer, I want to generate radiation pattern plots as bytes or HTML strings, so that I can display or save visualizations directly.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `plot_radiation_pattern` method with parameters: `plot_type` (literal "polar", "rectangular", or "3d_surface"), optional keyword `frequency_mhz` (float), optional keyword `plane` (literal "E", "H", or "both", default "both"), optional keyword `format` (literal "svg" or "png", default "svg"), optional keyword `width` (int, default 800), optional keyword `height` (int, default 600)
2. WHEN `plot_radiation_pattern` is called with plot_type "polar" or "rectangular", THE Simulator SHALL return raw image bytes by calling renderers directly
3. WHEN `plot_radiation_pattern` is called with plot_type "3d_surface", THE Simulator SHALL return an HTML string. The `format`, `width`, and `height` parameters are ignored for 3D.
4. WHEN `plot_radiation_pattern` is called without radiation pattern data, THE Simulator SHALL raise a `ModelError`
5. WHEN pattern data exists for only one frequency and frequency_mhz is omitted, THE Simulator SHALL auto-select that frequency
6. WHEN pattern data exists for multiple frequencies and frequency_mhz is omitted, THE Simulator SHALL raise a `ValidationError` listing available frequencies
7. FOR 3D surface, THE Simulator SHALL require at least 4 unique theta and 4 unique phi values in the pattern data, raising `ModelError` otherwise

### Requirement 11: Geometry Visualization

**User Story:** As a Python developer, I want to visualize the antenna wire geometry as interactive 3D HTML, so that I can inspect my design visually.

#### Acceptance Criteria

1. THE Simulator SHALL expose a `plot_geometry` method with no required parameters
2. WHEN `plot_geometry` is called with an existing model, THE Simulator SHALL return an HTML string containing a self-contained Plotly.js 3D visualization of the wire structure by calling the geometry renderer directly
3. WHEN `plot_geometry` is called without a model, THE Simulator SHALL raise a `ModelError`

### Requirement 12: Single-Parameter Optimization

**User Story:** As a Python developer, I want to optimize an antenna parameter against a target metric with typed inputs and outputs, so that I can automate antenna tuning.

#### Acceptance Criteria

1. THE Simulator SHALL expose an `optimize` method with positional parameters: `wire_index` (int), `property` (literal), `bounds` (tuple), `metric` (literal), `frequency_mhz` (float); and keyword-only parameters: `tolerance` (float, default 0.001), `max_iterations` (int, default 50), `threshold` (float, optional), `target_real` (float, required for target_impedance), `target_imag` (float, required for target_impedance)
2. WHEN `optimize` is called with valid parameters, THE Simulator SHALL return an `OptimizationResult` dataclass containing: optimal_value, achieved_metric, iterations, converged (bool), goal_satisfied (optional bool), and warnings (list, may be empty)
3. WHEN `optimize` is called without a model, THE Simulator SHALL raise a `ModelError`
4. WHEN all optimization iterations fail, THE Simulator SHALL raise a `SimulationError` indicating no valid results were obtained
5. WHEN optimization succeeds, THE Simulator SHALL leave the model in the optimized state (re-simulated at optimal value)
6. WHEN wire_index is out of range, metric is unknown, or target_impedance is missing target_real/target_imag, THE Simulator SHALL raise a `ValidationError`

### Requirement 13: Exception Hierarchy

**User Story:** As a Python developer, I want a clear exception hierarchy, so that I can handle different error conditions appropriately in try/except blocks.

#### Acceptance Criteria

1. THE library SHALL define a base exception class `NEC2Error` from which all other library exceptions inherit
2. THE library SHALL define `ValidationError` (subclass of NEC2Error) raised for invalid input parameters
3. THE library SHALL define `ModelError` (subclass of NEC2Error) raised when required preconditions are not met (no model, no results, no pattern data, insufficient data)
4. THE library SHALL define `SimulationError` (subclass of NEC2Error) raised when the NEC2 solver encounters an internal error or all optimization iterations fail
5. THE library SHALL NOT raise raw Python exceptions or return error dicts for any documented failure mode
6. ALL exceptions SHALL preserve the original error context in their message string

### Requirement 14: Result Dataclasses

**User Story:** As a Python developer, I want all API results as typed dataclasses, so that I get IDE support and can rely on stable field names.

#### Acceptance Criteria

1. THE library SHALL define result dataclasses in a dedicated `results.py` module: `ModelInfo`, `SimulationResult`, `ImpedancePoint`, `ImpedanceResult`, `PatternPoint`, `PatternResult`, `PlaneBeamwidth`, `BeamwidthResult`, `OptimizationResult`
2. THE library result dataclasses SHALL use Python `dataclasses.dataclass` decorator
3. THE library result dataclasses SHALL have type-annotated fields
4. Fields that are always present SHALL NOT be Optional; fields that may be absent depending on context (bandwidth, front-to-back ratio, goal_satisfied) MAY be Optional
5. FOR ALL Simulator methods that return results, THE return type annotation SHALL reference the corresponding result dataclass

### Requirement 15: Additive Code — No Breakage

**User Story:** As the project maintainer, I want the library API to be purely additive, so that existing MCP server functionality and tests remain unaffected.

#### Acceptance Criteria

1. THE library SHALL consist of new source files: `api.py`, `results.py`, `exceptions.py`; and a minor update to `__init__.py` (adding exports)
2. THE library SHALL NOT modify existing source files: `tools.py`, `server.py`, `model_manager.py`, `state.py`, `models.py`, `beamwidth.py`, or any renderer files
3. THE library SHALL import from existing modules but SHALL NOT alter their behavior
4. WHEN the MCP server runs via `server.py`, THE server SHALL function identically to before the library was added
5. ALL existing tests SHALL continue to pass unchanged after the library is added
6. New test files (`tests/test_api.py`, `tests/test_api_properties.py`) MAY be added
7. A `py.typed` marker file SHALL be added to enable type-checker support for library consumers
