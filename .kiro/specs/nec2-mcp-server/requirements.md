# Requirements Document

## Introduction

This document defines the requirements for an MCP (Model Context Protocol) server that wraps the NEC2 electromagnetic simulation engine for wire antenna modeling. The server uses PyNEC (Python bindings to nec2++) for in-process simulation and exposes tools via the MCP Python SDK (FastMCP pattern). It enables LLM-based agents to create antenna models, run frequency-domain simulations, and extract radiation pattern and impedance data — all through structured JSON interfaces.

## Glossary

- **MCP_Server**: The Model Context Protocol server application that exposes antenna simulation tools to MCP clients
- **PyNEC**: Python bindings to the nec2++ electromagnetic simulation engine (installed via `pip install pynec`)
- **Antenna_Model**: An in-memory representation of a wire antenna geometry including wire segments, excitation sources, loading elements, and ground configuration
- **Wire_Segment**: A straight conductor element defined by start point, end point, number of segments, and wire radius
- **Excitation_Source**: A voltage or current source applied to a specific segment of a wire, driving the antenna
- **Loading_Element**: An impedance (R, L, C) applied to wire segments to model traps, matching networks, or material losses
- **Ground_Model**: The ground plane configuration, which may be free-space, perfect ground, or a real/lossy ground defined by conductivity and dielectric constant (Sommerfeld-Norton model)
- **Frequency_Spec**: A specification of simulation frequencies — a single frequency, an explicit list, or a linear sweep defined by start, stop, and step values
- **Radiation_Pattern**: The far-field gain of the antenna as a function of azimuth and elevation angles, expressed in dBi
- **Impedance_Data**: The complex feed-point impedance (R + jX ohms) at each simulated frequency
- **SWR**: Standing Wave Ratio relative to a specified reference impedance (default 50 ohms)
- **Simulation_Result**: The complete output of a simulation run, containing radiation pattern data, impedance data, and SWR values for all requested frequencies

## Requirements

### Requirement 1: Antenna Model Creation

**User Story:** As an MCP client, I want to define a wire antenna model with geometry, sources, loads, and ground conditions, so that I can prepare it for electromagnetic simulation.

#### Acceptance Criteria

1. WHEN a `create_antenna_model` tool call is received with wire definitions containing between 1 and 2000 wires, THE MCP_Server SHALL create an Antenna_Model containing all specified Wire_Segments; IF the wire count is 0 or exceeds 2000, THE MCP_Server SHALL reject the request with an error response
2. WHEN a wire definition includes start point (x1, y1, z1), end point (x2, y2, z2), number of segments (1 to 2000), and wire radius (positive finite number in meters), THE MCP_Server SHALL validate that all coordinates are finite numbers, the number of segments is a positive integer no greater than 2000, and the wire radius is a positive finite number
3. WHEN an Excitation_Source is specified with a wire index and segment index, THE MCP_Server SHALL validate that the wire index references an existing wire and the segment index references an existing segment on that wire, and attach the source to the corresponding Wire_Segment in the Antenna_Model
4. WHEN a Loading_Element is specified with a wire index, segment index, and one or more of resistance (ohms), inductance (henries), or capacitance (farads) values (including zero or negative values), THE MCP_Server SHALL validate that the wire index and segment index reference existing elements and apply the load to the specified Wire_Segment
5. WHEN a Ground_Model is specified as "free_space", THE MCP_Server SHALL configure the simulation with no ground plane
6. WHEN a Ground_Model is specified as "perfect", THE MCP_Server SHALL configure the simulation with a perfectly conducting ground plane
7. WHEN a Ground_Model is specified as "real" with conductivity (a positive value in S/m) and dielectric constant (a value greater than or equal to 1.0), THE MCP_Server SHALL validate both parameters and configure the simulation using the Sommerfeld-Norton ground model
8. IF a wire definition contains invalid parameters (zero-length wire, non-positive segment count, segment count greater than 2000, or non-positive radius), THEN THE MCP_Server SHALL return an error response describing the validation failure
9. IF no Excitation_Source is provided, THEN THE MCP_Server SHALL return an error response indicating that at least one source is required
10. IF an Excitation_Source or Loading_Element references a wire index or segment index that does not exist in the Antenna_Model, THEN THE MCP_Server SHALL return an error response identifying the invalid reference
11. IF a Ground_Model is specified as "real" with conductivity that is not positive or dielectric constant less than 1.0, THEN THE MCP_Server SHALL return an error response describing the invalid ground parameters
12. IF the wire definitions exceed 2000 wires, THEN THE MCP_Server SHALL return an error response indicating the maximum wire count has been exceeded

### Requirement 2: Simulation Execution

**User Story:** As an MCP client, I want to run the NEC2 simulation at specified frequencies, so that I can obtain electromagnetic analysis results for the antenna model.

#### Acceptance Criteria

1. WHEN a `run_simulation` tool call is received with a single frequency value in MHz, THE MCP_Server SHALL execute the NEC2 solver at that frequency and return a Simulation_Result
2. WHEN a `run_simulation` tool call is received with an explicit list of frequencies in MHz containing between 1 and 1000 entries, THE MCP_Server SHALL execute the NEC2 solver at each frequency and return Simulation_Results for all frequencies; IF the list is empty (0 entries), THEN THE MCP_Server SHALL return an error response indicating that at least one frequency is required
3. WHEN a `run_simulation` tool call is received with a frequency sweep (start_mhz, stop_mhz, step_mhz) where start_mhz ≤ stop_mhz and step_mhz > 0 and an Antenna_Model exists, THE MCP_Server SHALL execute the NEC2 solver at each frequency from start to stop (inclusive) in step increments
4. IF no Antenna_Model has been created prior to a `run_simulation` call, THEN THE MCP_Server SHALL return an error response indicating that a model must be created first
5. IF a frequency value is zero or negative, THEN THE MCP_Server SHALL return an error response indicating the invalid frequency
6. IF a frequency sweep has step_mhz that would produce more than 1000 frequency points, THEN THE MCP_Server SHALL validate the sweep size before execution and return an error response indicating the sweep is too large
7. IF a frequency sweep has step_mhz that is zero or negative, THEN THE MCP_Server SHALL return an error response indicating the invalid step value
8. IF a frequency sweep has start_mhz greater than stop_mhz, THEN THE MCP_Server SHALL return an error response indicating that start frequency must not exceed stop frequency
9. IF the NEC2 solver encounters an internal computation failure, THEN THE MCP_Server SHALL return an error response containing the solver error description

### Requirement 3: Radiation Pattern Retrieval

**User Story:** As an MCP client, I want to retrieve the far-field radiation pattern from a completed simulation, so that I can analyze antenna directivity and gain characteristics.

#### Acceptance Criteria

1. WHEN a `get_radiation_pattern` tool call is received after a successful simulation, THE MCP_Server SHALL return gain values in dBi for the requested angular range
2. WHEN azimuth and elevation angle ranges are specified (start, stop, step in degrees), THE MCP_Server SHALL compute the radiation pattern at each angle combination within the valid bounds of 0–360° for azimuth and 0–180° for elevation, with a minimum step size of 1°
3. WHEN no angular range is specified, THE MCP_Server SHALL return the radiation pattern using default ranges of 0–360° azimuth (step 5°) and 0–180° elevation (step 5°)
4. THE MCP_Server SHALL include the maximum gain value and its direction (azimuth, elevation) in the response
5. IF the radiation pattern has a gain difference of 3 dB or more between the maximum gain direction and the direction 180° opposite in azimuth, THEN THE MCP_Server SHALL include the front-to-back ratio in dB in the response
6. IF no simulation has been run prior to the `get_radiation_pattern` call, THEN THE MCP_Server SHALL return an error response indicating that a simulation must be run first
7. WHEN a specific frequency is requested from a multi-frequency simulation, THE MCP_Server SHALL return the radiation pattern for that frequency only
8. IF a requested frequency does not match any frequency in the multi-frequency simulation results, THEN THE MCP_Server SHALL return an error response indicating the requested frequency was not simulated and listing the available frequencies
9. IF the specified angular range and step size would produce more than 100,000 data points, THEN THE MCP_Server SHALL return an error response indicating the requested pattern is too large

### Requirement 4: Impedance and SWR Retrieval

**User Story:** As an MCP client, I want to retrieve feed-point impedance and SWR data, so that I can evaluate antenna matching and bandwidth characteristics.

#### Acceptance Criteria

1. WHEN a `get_impedance` tool call is received after a successful simulation, THE MCP_Server SHALL return the complex impedance (resistance and reactance in ohms) for each simulated frequency
2. WHEN a reference impedance is specified (in ohms) as a positive real number, THE MCP_Server SHALL calculate SWR relative to that reference impedance
3. WHEN no reference impedance is specified, THE MCP_Server SHALL calculate SWR relative to 50 ohms
4. WHEN SWR calculations have been completed, THE MCP_Server SHALL include the frequency (in MHz) with the lowest SWR value in the response
5. IF at least two simulated frequencies have SWR ≤ 2.0 and the SWR exceeds 2.0 at both a lower and upper frequency within the simulated range, THEN THE MCP_Server SHALL include the 2:1 SWR bandwidth (interpolated lower and upper frequency bounds in MHz) in the response
6. IF no simulation has been run prior to the `get_impedance` call, THEN THE MCP_Server SHALL return an error response indicating that a simulation must be run first
7. IF the specified reference impedance is zero or negative, THEN THE MCP_Server SHALL return an error response indicating that the reference impedance must be a positive value

### Requirement 5: Server Lifecycle and Transport

**User Story:** As an MCP client, I want the server to communicate over standard MCP transports, so that I can integrate it with any MCP-compatible host application.

#### Acceptance Criteria

1. THE MCP_Server SHALL support the stdio transport for communication with MCP clients
2. THE MCP_Server SHALL register all tools with descriptive names and JSON Schema parameter definitions conforming to the MCP specification
3. WHEN the MCP_Server starts and PyNEC is importable, THE MCP_Server SHALL initialize successfully and begin accepting tool calls over stdio
4. IF PyNEC is not importable when the MCP_Server starts, THEN THE MCP_Server SHALL prevent server initialization entirely, write an error message indicating that the PyNEC dependency is not installed to stderr, and exit with a non-zero exit code
5. THE MCP_Server SHALL hold at most one Antenna_Model in memory at a time
6. WHEN a new `create_antenna_model` call is received while a model already exists, THE MCP_Server SHALL replace the existing model with the new one and discard any previous Simulation_Result; WHILE no new `create_antenna_model` call is received, THE MCP_Server SHALL preserve existing Simulation_Results and continue serving queries against them
7. IF a `run_simulation`, `get_radiation_pattern`, or `get_impedance` call is received after a model replacement but before a new simulation has been run, THEN THE MCP_Server SHALL return an error response indicating that a simulation must be run first

### Requirement 6: Structured Output Format

**User Story:** As an MCP client, I want simulation results returned as structured JSON with consistent units, so that I can reliably parse and visualize the data.

#### Acceptance Criteria

1. THE MCP_Server SHALL return all gain values as floating-point numbers in dBi
2. THE MCP_Server SHALL return all angles as floating-point numbers in degrees
3. THE MCP_Server SHALL return all impedance values as objects with "resistance" and "reactance" fields as floating-point numbers in ohms
4. THE MCP_Server SHALL return all frequency values as floating-point numbers in MHz
5. THE MCP_Server SHALL return radiation pattern data as an array of objects, each containing "azimuth_deg" (float, degrees), "elevation_deg" (float, degrees), and "gain_dbi" (float, dBi) fields
6. THE MCP_Server SHALL return impedance data as an array of objects, each containing "frequency_mhz" (float), "resistance_ohms" (float), "reactance_ohms" (float), and "swr" (float, value greater than or equal to 1.0) fields
7. IF the NEC2 solver produces evidence of convergence failure (detected via the negative-resistance heuristic: a passive antenna reporting negative resistance indicates the solver did not converge properly), THEN THE MCP_Server SHALL include a "warnings" array in the `run_simulation` response where each entry contains the warning type ("convergence") and the affected frequency in MHz. NOTE: PyNEC does not expose NEC2's internal convergence warning flags; negative resistance is the only reliable heuristic available through the Python bindings.
8. THE MCP_Server SHALL wrap every tool response in a JSON object containing a "success" boolean field, and either a "data" field (on success) or an "error" field with a human-readable message (on failure)
9. IF a simulation produces no radiation pattern data points for a requested angular range, THEN THE MCP_Server SHALL return an error response indicating that the requested angular range produced no data points


## Implementation Notes

The following notes capture findings from the implementation phase that clarify or extend the requirements:

### PyNEC Dependency

- PyNEC (pip package `pynec`) has no pre-built Windows wheels. Building from source requires: Python 3.10+, MSVC 14.0+ (Visual Studio with C++ workload), SWIG, and numpy.
- The pip sdist is incomplete — the `necpp_src` submodule must be cloned separately from GitHub (`git clone --recursive https://github.com/tmolteno/python-necpp.git`).
- A `config.h` file must be manually created for Windows builds (normally generated by autoconf on Linux).
- The `install.bat` script in the project root automates the full build process.

### Frequency Units

- All PyNEC frequency-related API calls use MHz (not Hz). The `fr_card` accepts frequencies directly in MHz.
- Frequency sweeps are inclusive of the stop frequency — if the step doesn't land exactly on stop, it is appended as the final point.

### Radiation Pattern Data Access

- PyNEC's `get_gain_tot()` returns a flat numpy array of total gain in dBi, indexed as `theta_idx * n_phi + phi_idx` (phi varies fastest).
- Each `rp_card()` call appends results at an incrementing index. The server tracks `rp_call_count` in ServerState to read the correct index.
- `get_gain()` only returns n_theta values (one per elevation at phi=0) — insufficient for full 2D patterns.

### Impedance Data Access

- `get_input_parameters(index).get_impedance()` returns a list of Python complex numbers (one per excitation source), not separate real/imaginary arrays.
- All frequency paths (single, list, sweep) use individual fr_card+rp_card pairs per frequency. The result index is tracked cumulatively via `state.rp_call_count` and incremented for each pair. This avoids native sweep mode mislabeling and ensures correct indexing across multiple `run_simulation` calls on the same model.
- The `run_simulation` response includes impedance data directly (resistance and reactance for each frequency) in addition to storing it for later `get_impedance` queries.

### Ground Model Behavior

- `geometry_complete(ground_flag)` requires `ground_flag=1` when any ground (perfect or real) is present, `ground_flag=0` for free space.
- The Sommerfeld-Norton real ground model (`gn_card` type 2) takes dielectric constant as the 3rd parameter and conductivity as the 4th.

### Input Validation

- All numeric inputs that represent physical quantities (frequencies, conductivity, dielectric constant, reference impedance, angular steps) must be finite — NaN and Infinity are rejected at the validation layer using `math.isfinite()`.
- The `frequency_mhz` selector in `get_radiation_pattern` is validated for positivity and finiteness.
- The `reference_impedance` in `get_impedance` is validated for positivity and finiteness.
- The `step_deg` in `AngularRange` is validated for finiteness and minimum value (≥ 1.0).

### Known Limitations

- **Convergence warnings** (Requirement 6.7): PyNEC's Python bindings do not expose NEC2's internal convergence warning flags directly. The server implements a single reliable heuristic: negative resistance values in impedance results trigger a `"warnings"` array in the `run_simulation` response (a passive antenna should never have negative resistance, so this reliably indicates solver convergence failure). Radiation pattern values of -999.99 dBi are **not** treated as warnings — they represent legitimate antenna nulls where gain is theoretically -∞ (e.g., along the wire axis of a dipole).
