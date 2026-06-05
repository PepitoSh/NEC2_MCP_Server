# NEC2 MCP Server — Feature Roadmap

This document outlines features and enhancements for the NEC2 MCP Server, ordered by implementation sequence.

## Current State (v0.3.0)

The server provides eleven tools across two completed development phases:

**Core simulation (Phase 0, v0.1.0):**
- `create_antenna_model` — Wire geometry, sources, loads, ground
- `run_simulation` — Frequency-domain solver execution
- `get_radiation_pattern` — Far-field gain extraction
- `get_impedance` — Impedance, SWR, bandwidth analysis

**Session persistence (Phase 1, v0.2.0):**
- `save_model` — Serialize to native JSON or NEC2 card deck format
- `load_model` — Load from native JSON or NEC2 card deck format

**Analysis & visualization (Phase 2, v0.3.0):**
- `get_beamwidth` — Beamwidth computation in E/H planes
- `plot_impedance` — SWR, Smith chart, Z vs frequency plots (SVG/PNG)
- `plot_radiation_pattern` — Polar, rectangular, 3D surface plots (SVG/PNG/HTML)
- `plot_geometry` — Interactive 3D wire structure visualization (HTML)
- `optimize_antenna` — Golden section search single-parameter optimizer

658 tests passing (property-based + unit + integration).

---

## Phase 0: Core Simulation ✅ COMPLETE (v0.1.0)

### Tools
- `create_antenna_model` — Wire geometry, sources, loads, ground
- `run_simulation` — Frequency-domain solver execution
- `get_radiation_pattern` — Far-field gain extraction
- `get_impedance` — Impedance, SWR, bandwidth analysis

---

## Phase 1: Session Persistence ✅ COMPLETE (v0.2.0)

### 1.1 Save/Load Antenna Designs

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

## Phase 2: Analysis & Visualization ✅ COMPLETE (v0.3.0)

### 2.1 Beamwidth Calculation ✅

Compute -3dB (or configurable threshold) beamwidth in principal planes from existing pattern data.

**Tool:** `get_beamwidth`
- Inputs: frequency, plane (E/H/both), threshold_db (default 3)
- Returns: beamwidth_deg, beam_center_deg, peak_gain_dbi
- Computes: E-plane (elevation cut at max-gain azimuth), H-plane (azimuth cut at max-gain elevation)

### 2.2 SWR/Impedance Plotting ✅

Generate SWR vs frequency, Smith chart, and impedance vs frequency plots.

**Tool:** `plot_impedance`
- Inputs: reference impedance, plot type (swr_vs_freq / smith_chart / z_vs_freq), format (svg/png)
- Returns: Base64-encoded SVG (default) or PNG
- Default dimensions: 800×600 px
- Architecture: Rendered via PlotRenderer protocol (MatplotlibRenderer)
- Server-level watermark support via environment variables

### 2.3 Radiation Pattern Plotting ✅

Generate polar, rectangular, and interactive 3D radiation pattern plots.

**Tool:** `plot_radiation_pattern`
- Inputs: frequency, plane (E/H/both), plot type (polar/rectangular/3d_surface), format (svg/png for 2D, HTML for 3D)
- Returns: Base64-encoded SVG/PNG for 2D, self-contained HTML with embedded Plotly.js for 3D
- 3D: surface radius proportional to linear power gain, normalized to peak (max=1.0, min=0.01 for nulls), colored by gain magnitude
- Architecture: All rendering via PlotRenderer protocol (matplotlib for 2D, Plotly for 3D)

### 2.4 Antenna Geometry Visualization ✅

Interactive 3D view of the antenna wire structure, feed points, and ground plane.

**Tool:** `plot_geometry`
- Inputs: none required (operates on current model state)
- Returns: Self-contained HTML with embedded Plotly.js
- Renders: wire elements as 3D line segments, feed point markers, ground plane (if applicable)
- No simulation needed — works immediately after `create_antenna_model`
- Architecture: PlotlyRenderer via PlotRenderer protocol

### 2.5 Single-Parameter Optimizer ✅

Iteratively adjust one antenna dimension to meet a target.

**Tool:** `optimize_antenna`
- Inputs: parameter to vary (wire length, height, coordinates), target metric (min SWR, max gain, target impedance), frequency, bounds, tolerance
- Algorithm: Golden section search (no external deps, no scipy)
- Returns: optimal parameter value, achieved metric, iteration count, convergence status, goal_satisfied
- Accepts optional target threshold for goal satisfaction checking
- Leaves model in optimal state after completion
- Penalty values for failed simulations (search continues past solver errors)

### 2.6 PlotRenderer Abstraction ✅

- Protocol-based renderer interface (swappable backends)
- Factory pattern with lazy imports (matplotlib/plotly loaded on demand)
- Stateless renderer instances (shared safely)

### 2.7 Watermark Support ✅

- Optional server-level configuration via environment variables
- Text or image watermarks (mutually exclusive)
- Configurable opacity, position, font size
- Applied consistently to all 2D and 3D plot outputs


---

## Phase 3: Feedline & Metrics (Next)

### 3.1 Matching Network Design
**Effort:** Medium

Design L/T/Pi matching networks and baluns/ununs for the simulated antenna.

**New tool:** `design_matching_network`
- Inputs: antenna impedance (from simulation), target impedance, topology (L/T/Pi/stub/balun/unun), frequency
- Returns: component values (L, C), network Q, bandwidth, schematic description
- Supports: series/shunt configurations, stub matching, transformer ratios (1:1 choke balun, 4:1 unun, 9:1 unun, arbitrary ratio)

### 3.2 Current Distribution
**Effort:** Low

Return segment current magnitudes and phases along each wire.

**New tool:** `get_currents`
- Inputs: frequency
- Returns: array of {wire_index, segment_index, current_magnitude, current_phase_deg, position_along_wire}
- PyNEC API: `get_structure_currents()`

### 3.3 Antenna Metrics Summary
**Effort:** Low

Single-call summary of key antenna performance metrics.

**New tool:** `get_antenna_summary`
- Returns: max gain, F/B ratio, beamwidth (E/H), impedance at center freq, SWR bandwidth, efficiency estimate

### 3.4 Efficiency and Loss Analysis
**Effort:** Low

Compute radiation efficiency accounting for ground losses and load losses.

**New tool:** `get_efficiency`
- Inputs: frequency
- Returns: radiation_efficiency_pct, ground_loss_db, load_loss_db, total_input_power, radiated_power

### 3.5 Transmission Line Modeling
**Effort:** Medium

Model feedline effects on impedance (coax, ladder line, open wire).

**New tool:** `add_transmission_line`
- Inputs: characteristic impedance, length_m, velocity_factor, loss_db_per_100m, frequency
- Returns: impedance at transmitter end, total system SWR, mismatch loss
- Note: Post-simulation analytical transform — does not re-run NEC2

---

## Phase 4: Optimization & Comparison

### 4.1 Multi-Parameter Optimizer
**Effort:** High

Optimize multiple dimensions simultaneously (e.g., Yagi element lengths and spacings).

**New tool:** `optimize_multi`
- Algorithm: Nelder-Mead simplex or differential evolution (scipy)
- Returns: optimal parameters, Pareto front for multi-objective

### 4.2 Frequency Agility / Bandwidth Optimizer
**Effort:** Medium

Find antenna dimensions that maximize usable bandwidth.

**New tool:** `optimize_bandwidth`
- Inputs: target band, max acceptable SWR, parameter to vary
- Returns: optimal dimensions, achieved bandwidth, SWR curve

### 4.3 Stacking / Array Analysis
**Effort:** Medium

Model stacked arrays with phasing.

**New tool:** `create_array`
- Supports: H-stack, V-stack, cross-polarized

### 4.4 Antenna Comparison
**Effort:** Medium

Store multiple named antenna configurations and compare them.

**New tool:** `compare_antennas`
- Returns: comparison table (gain, SWR, bandwidth, beamwidth, F/B for each)

---

## Phase 5: Advanced Analysis

### 5.1 Near-Field Calculation
**Effort:** Medium

Compute E and H field strength at specified observation points.

**New tool:** `get_near_field`
- PyNEC API: `ne_card()` / `nh_card()`

### 5.2 Mutual Coupling Analysis
**Effort:** Medium

Analyze coupling between antenna elements or between separate antennas.

**New tool:** `get_mutual_coupling`

### 5.3 Batch Simulation
**Effort:** Medium

Run multiple simulations in one call (parameter sweeps).

**New tool:** `batch_simulate`

### 5.4 Report Generation
**Effort:** Medium

Generate a complete antenna analysis report in Markdown with embedded plots.

**New tool:** `generate_report`

---

## Phase 6: Environment & Experimental

### 6.1 Terrain Modeling
**Effort:** High

Model antenna performance over irregular terrain.

### 6.2 Real-Time Tuning Mode
**Effort:** High

Interactive mode where small parameter changes produce instant feedback.

---

## Implementation Priority Matrix

| Feature | Impact | Effort | Priority |
|---------|--------|--------|----------|
| ~~Session persistence (save/load)~~ | ~~High~~ | ~~Low~~ | ~~P0 ✅~~ |
| ~~Beamwidth calculation~~ | ~~High~~ | ~~Low~~ | ~~P1 ✅~~ |
| ~~SWR/impedance plotting~~ | ~~High~~ | ~~Low~~ | ~~P1 ✅~~ |
| ~~Radiation pattern plotting (2D + 3D)~~ | ~~High~~ | ~~Medium~~ | ~~P1 ✅~~ |
| ~~Single-parameter optimizer~~ | ~~High~~ | ~~Medium~~ | ~~P1 ✅~~ |
| ~~PlotRenderer abstraction~~ | ~~High~~ | ~~Low~~ | ~~P1 ✅~~ |
| ~~Plot watermarking~~ | ~~Low~~ | ~~Low~~ | ~~P1 ✅~~ |
| Geometry visualization | Medium | Low | **P1 ✅** |
| Matching network design (+ baluns/ununs) | High | Medium | **P2 ⭐ NEXT** |
| Current distribution | Medium | Low | **P2** |
| Antenna metrics summary | Medium | Low | **P2** |
| Efficiency analysis | Medium | Low | **P2** |
| Transmission line modeling | Medium | Medium | **P2** |
| Multi-parameter optimizer | Medium | High | **P3** |
| Bandwidth optimizer | Medium | Medium | **P3** |
| Stacking/array analysis | Medium | Medium | **P3** |
| Antenna comparison | Medium | Medium | **P3** |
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
| ~~2D plotting~~ | ~~`matplotlib` ≥ 3.7~~ ✅ Installed |
| ~~3D radiation pattern~~ | ~~`plotly` ≥ 5.15~~ ✅ Installed |
| ~~Single-parameter optimizer~~ | ~~No external deps~~ ✅ Built in |
| Multi-parameter optimizer | `scipy` (add to dependencies) |
| Near-field | PyNEC `ne_card()` / `nh_card()` support |
| Terrain | Multiple ground model support in PyNEC |

---

## Versioning Plan

| Version | Features | Status |
|---------|----------|--------|
| v0.1.0 | Core simulation (create, simulate, pattern, impedance) | ✅ Complete |
| v0.2.0 | Session persistence (save/load), NEC import/export | ✅ Complete |
| v0.3.0 | Beamwidth, plotting (SWR/Smith/polar/rectangular/3D), optimizer, watermarking | ✅ Complete |
| v0.4.0 | Matching network, current distribution, efficiency, transmission line | Planned |
| v0.5.0 | Multi-parameter optimizer, bandwidth optimizer, stacking, comparison | Planned |
| v0.6.0 | Batch simulation, report generation | Planned |
| v1.0.0 | Near-field, mutual coupling, terrain, real-time tuning | Planned |
