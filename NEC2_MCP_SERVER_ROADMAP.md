# NEC2 MCP Server — Feature Roadmap

This document outlines features and enhancements for the NEC2 MCP Server, ordered by implementation sequence.

## Current State (v0.2.0)

The server provides six core tools:
- `create_antenna_model` — Wire geometry, sources, loads, ground
- `run_simulation` — Frequency-domain solver execution
- `get_radiation_pattern` — Far-field gain extraction
- `get_impedance` — Impedance, SWR, bandwidth analysis
- `save_model` — Serialize to native JSON or NEC2 card deck format
- `load_model` — Load from native JSON or NEC2 card deck format

315 tests passing, 24 correctness properties verified.

---

## Phase 1: Session Persistence ✅ COMPLETE

### 1.1 Save/Load Antenna Designs
**Status:** Implemented in v0.2.0

Save and restore antenna models in two formats:
- **Native JSON** — structured, versioned format for database storage and RAG processing (includes simulation results, metadata)
- **NEC card deck** — standard .nec format for interoperability with EZNEC, 4nec2, xnec2c, cocoaNEC

**Tools:** `save_model` / `load_model`
- Supports `format="native"` and `format="nec"`
- Native format preserves full double-precision fidelity and simulation results
- NEC format produces EZNEC Pro2+ v7.0-compatible output
- Metadata (name, description, tags) auto-fills from state on subsequent saves
- Batch error reporting on NEC import (all validation errors reported at once)
- Atomic state replacement (failed loads preserve existing model)
- No file I/O — server returns/accepts string content only

---

## Phase 2: Analysis & Visualization (P1)

### 2.1 Beamwidth Calculation
**Effort:** Low

Compute -3dB beamwidth in principal planes from existing pattern data.

**New tool:** `get_beamwidth`
- Inputs: frequency, plane (E/H/both), threshold_db (default -3)
- Returns: beamwidth_deg, beam_center_deg, directivity_dbi
- Computes: E-plane (elevation cut at max-gain azimuth), H-plane (azimuth cut at max-gain elevation)

### 2.2 SWR/Impedance Plotting
**Effort:** Low

Generate SWR vs frequency and Smith chart plots.

**New tool:** `plot_impedance`
- Inputs: reference impedance, plot type (swr_vs_freq / smith_chart / z_vs_freq)
- Returns: Base64-encoded PNG image
- Markers for: min SWR, 2:1 bandwidth edges, band limits

### 2.3 Radiation Pattern Plotting
**Effort:** Medium

Generate polar and rectangular plot images (PNG) of radiation patterns using matplotlib.

**New tool:** `plot_radiation_pattern`
- Inputs: frequency, plane (E/H/both), plot type (polar/rectangular), image format
- Returns: Base64-encoded PNG image
- Supports: azimuth cuts, elevation cuts, 3D surface plots
- Use cases: Visual pattern inspection, documentation, reports

### 2.4 Single-Parameter Optimizer
**Effort:** Medium

Iteratively adjust one antenna dimension to meet a target.

**New tool:** `optimize_antenna`
- Inputs: parameter to vary (wire length, height, spacing), target metric (min SWR, max gain, target impedance), frequency, bounds, tolerance
- Algorithm: Golden section search or Brent's method (no external deps)
- Returns: optimal parameter value, achieved metric, iteration count
- Example: "Find dipole length for SWR < 1.5 at 14.175 MHz"

### 2.5 Predefined Antenna Templates
**Effort:** Medium

Quick-start templates for common antenna types.

**New tool:** `create_from_template`
- Templates: dipole, inverted-V, vertical, ground_plane, yagi (2/3/5 element), quad, delta_loop, end_fed_half_wave, J-pole, slim_jim, collinear
- Inputs: template name, design frequency, optional overrides (height, wire diameter, ground type)
- Returns: creates the model automatically with correct geometry
- Example: `create_from_template(template="yagi_3el", frequency_mhz=144.0, height_m=10)`

---

## Phase 3: Feedline & Metrics (P2)

### 3.1 Matching Network Design
**Effort:** Medium

Design L/T/Pi matching networks for the simulated antenna.

**New tool:** `design_matching_network`
- Inputs: antenna impedance (from simulation), target impedance, topology (L/T/Pi/stub), frequency
- Returns: component values (L, C), network Q, bandwidth, schematic description
- Supports: series/shunt configurations, stub matching

### 3.2 Current Distribution
**Effort:** Low

Return segment current magnitudes and phases along each wire.

**New tool:** `get_currents`
- Inputs: frequency
- Returns: array of {wire_index, segment_index, current_magnitude, current_phase_deg, position_along_wire}
- PyNEC API: `get_structure_currents()`
- Use cases: Verify feed point, check for current imbalance, educational

### 3.3 Antenna Metrics Summary
**Effort:** Low

Single-call summary of key antenna performance metrics.

**New tool:** `get_antenna_summary`
- Returns: max gain, F/B ratio, beamwidth (E/H), impedance at center freq, SWR bandwidth, efficiency estimate
- Useful for quick comparisons without multiple tool calls

### 3.4 Efficiency and Loss Analysis
**Effort:** Low

Compute radiation efficiency accounting for ground losses and load losses.

**New tool:** `get_efficiency`
- Inputs: frequency
- Returns: radiation_efficiency_pct, ground_loss_db, load_loss_db, total_input_power, radiated_power
- Derived from: input power vs radiated power in pattern integration

### 3.5 Transmission Line Modeling
**Effort:** Medium

Model feedline effects on impedance.

**New tool:** `add_transmission_line`
- Inputs: characteristic impedance, length_m, velocity_factor, loss_db_per_100m, frequency
- Returns: impedance at transmitter end, total system SWR, mismatch loss
- Supports: coax, ladder line, open wire

---

## Phase 4: Optimization & Comparison (P3)

### 4.1 Multi-Parameter Optimizer
**Effort:** High

Optimize multiple dimensions simultaneously (e.g., Yagi element lengths and spacings).

**New tool:** `optimize_multi`
- Inputs: parameters list with bounds, objective function (weighted combination of gain, SWR, F/B), constraints
- Algorithm: Nelder-Mead simplex or differential evolution (scipy)
- Returns: optimal parameters, Pareto front for multi-objective
- Example: "Optimize 3-element Yagi for max gain with SWR < 2:1"

### 4.2 Frequency Agility / Bandwidth Optimizer
**Effort:** Medium

Find antenna dimensions that maximize usable bandwidth.

**New tool:** `optimize_bandwidth`
- Inputs: target band (start/stop MHz), max acceptable SWR, parameter to vary
- Returns: optimal dimensions, achieved bandwidth, SWR curve
- Example: "Maximize 2:1 SWR bandwidth across the entire 20m band"

### 4.3 Stacking / Array Analysis
**Effort:** Medium

Model stacked arrays with phasing.

**New tool:** `create_array`
- Inputs: base element, stacking distance, number of elements, phasing
- Returns: combined pattern, gain improvement, impedance at feed
- Supports: H-stack, V-stack, cross-polarized

### 4.4 Antenna Comparison
**Effort:** Medium

Store multiple named antenna configurations and compare them.

**New tool:** `compare_antennas`
- Inputs: list of named model configs, frequency or sweep, metrics to compare
- Returns: comparison table (gain, SWR, bandwidth, beamwidth, F/B for each)
- Supports: side-by-side polar plots

### 4.5 NEC File Import/Export ✅ COMPLETE
**Status:** Implemented in v0.2.0 (as part of `save_model` / `load_model` with `format="nec"`)

Import standard .nec card deck files and export models as .nec files.

- Supports: standard NEC2 card format (CM, CE, GW, GE, GN, EX, FR, RP, LD, EN)
- Fortran-style fixed-column format output (EZNEC Pro2+ v7.0 compatible)
- Tolerant parser: handles comma/space/tab delimiters, mixed case, blank lines
- Use cases: Interop with EZNEC, 4nec2, xnec2c, cocoaNEC

---

## Phase 5: Advanced Analysis (P4)

### 5.1 Near-Field Calculation
**Effort:** Medium

Compute E and H field strength at specified observation points.

**New tool:** `get_near_field`
- Inputs: observation points (list of x,y,z), frequency, field type (E/H/both)
- Returns: field magnitude and phase at each point
- PyNEC API: `ne_card()` / `nh_card()`
- Use cases: EMC analysis, safety compliance, coupling studies

### 5.2 Mutual Coupling Analysis
**Effort:** Medium

Analyze coupling between antenna elements or between separate antennas.

**New tool:** `get_mutual_coupling`
- Inputs: source wire index, observation wire index, frequency
- Returns: mutual impedance (Z12), coupling coefficient, isolation_db
- Use cases: Array design, co-site interference, stacking studies

### 5.3 Batch Simulation
**Effort:** Medium

Run multiple simulations in one call (parameter sweeps).

**New tool:** `batch_simulate`
- Inputs: base model, parameter to sweep (height, length, element spacing), range, metric to collect
- Returns: table of parameter vs metric values
- Use cases: Height study, length trimming chart, spacing optimization

### 5.4 Report Generation
**Effort:** Medium

Generate a complete antenna analysis report.

**New tool:** `generate_report`
- Returns: Markdown document with all plots, tables, and analysis
- Includes: model description, SWR curve, radiation patterns (E/H plane), impedance data, beamwidth, efficiency
- Format: Markdown with embedded base64 images

---

## Phase 6: Environment & Experimental (P5)

### 6.1 Terrain Modeling
**Effort:** High

Model antenna performance over irregular terrain.

- Multiple ground planes at different heights
- Sloped ground approximation
- Cliff-edge diffraction effects

### 6.2 Real-Time Tuning Mode
**Effort:** High

Interactive mode where small parameter changes produce instant feedback.

- Cache the NEC context and only re-solve changed parameters
- Useful for: "What happens if I raise the dipole 0.5m?"
- Requires: incremental solver or fast re-solve strategy

---

## Implementation Priority Matrix

| Feature | Impact | Effort | Priority |
|---------|--------|--------|----------|
| ~~**Session persistence (save/load designs)**~~ | ~~**High**~~ | ~~**Low**~~ | ~~**P0 ✅**~~ |
| Beamwidth calculation | High | Low | **P1** ⭐ NEXT UP |
| SWR/impedance plotting | High | Low | **P1** |
| Radiation pattern plotting | High | Medium | **P1** |
| Single-parameter optimizer | High | Medium | **P1** |
| Antenna templates | High | Medium | **P1** |
| Matching network design | High | Medium | **P2** |
| Current distribution | Medium | Low | **P2** |
| Antenna metrics summary | Medium | Low | **P2** |
| Efficiency analysis | Medium | Low | **P2** |
| Transmission line modeling | Medium | Medium | **P2** |
| Multi-parameter optimizer | Medium | High | **P3** |
| Bandwidth optimizer | Medium | Medium | **P3** |
| Stacking/array analysis | Medium | Medium | **P3** |
| Antenna comparison | Medium | Medium | **P3** |
| ~~NEC file import/export~~ | ~~Low~~ | ~~Medium~~ | ~~**P3 ✅**~~ |
| Near-field calculation | Low | Medium | **P4** |
| Mutual coupling | Low | Medium | **P4** |
| Batch simulation | Low | Medium | **P4** |
| Report generation | Low | Medium | **P4** |
| Terrain modeling | Low | High | **P5** |
| Real-time tuning | Low | High | **P5** |

---

## Dependencies

| Feature | Requires |
|---------|----------|
| All plotting | `matplotlib` (add to dependencies) |
| Multi-parameter optimizer | `scipy` (add to dependencies) |
| Smith chart | `matplotlib` + custom polar projection |
| ~~NEC file import~~ | ~~NEC2 card format parser (custom)~~ ✅ Implemented |
| Near-field | PyNEC `ne_card()` / `nh_card()` support |
| Terrain | Multiple ground model support in PyNEC |

---

## Versioning Plan

| Version | Features |
|---------|----------|
| v0.1.0 | Core simulation (create, simulate, pattern, impedance) ✅ |
| v0.2.0 | Session persistence (save/load), NEC import/export ✅ |
| v0.3.0 | Beamwidth, antenna summary, plotting (pattern + SWR) |
| v0.4.0 | Single-parameter optimizer, antenna templates |
| v0.5.0 | Matching network, current distribution, efficiency, transmission line |
| v0.6.0 | Multi-parameter optimizer, bandwidth optimizer, stacking, comparison |
| v0.7.0 | Batch simulation, report generation |
| v1.0.0 | Near-field, mutual coupling, terrain, real-time tuning |
