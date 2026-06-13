# NEC2 MCP Server — Integration Guide

This document describes the `nec2-mcp-server` package (v0.3.0) for use in projects that consume it as an MCP tool provider. It covers what the server does, how to configure it, the tool API surface, and usage patterns for LLM-based orchestration.

## What It Is

A Model Context Protocol (MCP) server that wraps the NEC2 electromagnetic simulation engine. It lets any MCP-compatible client (LLM agents, chat interfaces, orchestrators) create wire antenna models, run frequency-domain simulations, retrieve radiation pattern and impedance data, generate plots, and optimize designs — all through structured JSON tool calls.

The server runs as a standalone process communicating over **stdio** (JSON-RPC). It requires no GUI and no network access. Optional watermark configuration is passed via environment variables.

## Installation

### From Source (Current — Required for Windows)

PyNEC does not publish pre-built Windows wheels. Use the provided installer:

```bash
git clone --recursive <repo-url>
cd NEC2_MCP_Server
install.bat          # Clones PyNEC, builds C++ bindings, installs dependencies
```

**Prerequisites:** Python ≥ 3.10, Visual Studio with C++ Desktop Development workload, SWIG.

### From PyPI (Future)

Once the package is published:

```bash
pip install nec2-mcp-server
```

> **Note**: Even from PyPI, `pynec` requires a C++ compiler during installation. On Linux/macOS, a standard `gcc`/`clang` toolchain suffices.

### Runtime Dependencies

- `pynec` — NEC2++ C++ bindings for Python
- `fastmcp` — MCP server framework
- `pydantic` — Input validation
- `matplotlib` ≥ 3.7 — 2D plot rendering (SWR, Smith chart, polar, rectangular)
- `plotly` ≥ 5.15 — 3D radiation pattern rendering (self-contained HTML)

## Running the Server

```bash
python -m nec2_mcp_server
```

The server starts immediately and listens on stdin/stdout for MCP JSON-RPC messages. It holds one antenna model in memory at a time (replaced on each `create_antenna_model` or `load_model` call).

### Optional: Watermark Configuration

Set environment variables before starting the server to add watermarks to all plot outputs:

| Variable | Description | Default |
|----------|-------------|---------|
| `NEC2_WATERMARK_TEXT` | Text watermark (mutually exclusive with image) | — |
| `NEC2_WATERMARK_IMAGE_BASE64` | Base64-encoded PNG image (mutually exclusive with text) | — |
| `NEC2_WATERMARK_OPACITY` | Opacity (0.05–0.5) | 0.15 |
| `NEC2_WATERMARK_POSITION` | Position enum (bottom_right, bottom_left, top_right, top_left, center) | bottom_right |
| `NEC2_WATERMARK_FONT_SIZE_PX` | Font size for text watermarks | 10 |

If neither `NEC2_WATERMARK_TEXT` nor `NEC2_WATERMARK_IMAGE_BASE64` is set, watermarking is disabled.

## MCP Client Configuration

Add this to your MCP client configuration (e.g., `.kiro/settings/mcp.json`, Claude Desktop config, or your custom orchestrator):

```json
{
  "mcpServers": {
    "nec2-antenna-sim": {
      "command": "python",
      "args": ["-m", "nec2_mcp_server"],
      "disabled": false,
      "autoApprove": [
        "create_antenna_model",
        "run_simulation",
        "get_radiation_pattern",
        "get_impedance",
        "save_model",
        "load_model",
        "get_beamwidth",
        "plot_impedance",
        "plot_radiation_pattern",
        "plot_geometry",
        "optimize_antenna"
      ]
    }
  }
}
```

## Tools API Reference

The server exposes eleven tools. All responses use a consistent envelope:

```json
{"success": true, "data": { ... }}
{"success": false, "error": "Human-readable error message"}
```

---

### `create_antenna_model`

Define antenna geometry with wires, excitation sources, optional loads, and optional ground.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `wires` | array | Yes | Wire definitions (1–2000) |
| `sources` | array | Yes | Excitation sources (≥1) |
| `loads` | array | No | Loading elements (R, L, C) |
| `ground` | object | No | Ground plane configuration |

**Wire definition:**

| Field | Type | Description |
|-------|------|-------------|
| `x1, y1, z1` | float | Start point (meters) |
| `x2, y2, z2` | float | End point (meters) |
| `segments` | int | Number of segments (1–2000) |
| `radius` | float | Wire radius (meters, positive) |

**Source definition:**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `wire_index` | int | — | 0-based index into wires array |
| `segment_index` | int | — | 1-based segment on that wire |
| `voltage_real` | float | 1.0 | Real part of excitation voltage |
| `voltage_imag` | float | 0.0 | Imaginary part of excitation voltage |

**Load definition:**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `wire_index` | int | — | 0-based index into wires array |
| `segment_index` | int | — | 1-based segment on that wire |
| `resistance` | float | 0.0 | Resistance (ohms) |
| `inductance` | float | 0.0 | Inductance (henries) |
| `capacitance` | float | 0.0 | Capacitance (farads) |

**Ground model:**

| Field | Type | Description |
|-------|------|-------------|
| `type` | string | `"free_space"`, `"perfect"`, or `"real"` |
| `conductivity` | float | Required for `"real"` (S/m, positive) |
| `dielectric_constant` | float | Required for `"real"` (≥ 1.0) |

**Returns:** Model metadata (wire count, source count, total segments, ground type).

---

### `run_simulation`

Execute the NEC2 solver at specified frequencies. Exactly one frequency specification must be provided.

**Parameters (mutually exclusive):**

| Parameter | Type | Description |
|-----------|------|-------------|
| `single_mhz` | float | A single frequency (positive) |
| `list_mhz` | array of float | 1–1000 explicit frequencies (all positive) |
| `sweep` | object | Linear sweep: `{start_mhz, stop_mhz, step_mhz}` |

**Sweep object:**

| Field | Type | Description |
|-------|------|-------------|
| `start_mhz` | float | Start frequency (positive, ≤ stop_mhz) |
| `stop_mhz` | float | Stop frequency (positive) |
| `step_mhz` | float | Step size (positive, max 1000 points) |

**Returns:** Impedance data at each frequency point (resistance, reactance, frequency).

**Prerequisite:** `create_antenna_model` must be called first.

---

### `get_radiation_pattern`

Retrieve far-field gain data after a simulation has been run.

**Parameters (all optional):**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `azimuth` | object | 0–360°, step 5° | `{start_deg, stop_deg, step_deg}` |
| `elevation` | object | 0–180°, step 5° | `{start_deg, stop_deg, step_deg}` |
| `frequency_mhz` | float | — | Select frequency from multi-freq results |

**Constraints:**
- Azimuth: 0–360°, step ≥ 1°
- Elevation: 0–180°, step ≥ 1°
- Total data points (azimuth × elevation) must not exceed 100,000

**Returns:**
- Array of `{azimuth_deg, elevation_deg, gain_dbi}` points
- Maximum gain value and direction
- Front-to-back ratio (when applicable)

**Prerequisite:** `run_simulation` must be called first.

---

### `get_impedance`

Retrieve feed-point impedance, SWR, and bandwidth data.

**Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `reference_impedance` | float | 50.0 | Reference impedance for SWR (ohms, positive) |

**Returns:**
- Complex impedance at each frequency (R + jX)
- SWR at each frequency
- Minimum SWR frequency
- 2:1 SWR bandwidth (when applicable)

**Prerequisite:** `run_simulation` must be called first.

---

### `save_model`

Save the current antenna model in native JSON or NEC2 card deck format.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `format` | string | Yes | `"native"` (JSON for DB/RAG) or `"nec"` (NEC2 card deck) |
| `metadata` | object | Conditional | Required for native format unless metadata is already stored from a previous load. Object with `name`, `description`, `tags`. |
| `comments` | array | No | Comment strings for NEC format (max 20, each max 76 chars) |

**Metadata object (for native format):**

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Model name (1–200 characters) |
| `description` | string | Model description (1–2000 characters) |
| `tags` | array of string | 1–20 tags, each 1–50 characters |

**Returns:** `{"content": "..."}` — the serialized model as a string (JSON or NEC card deck).

**Notes:**
- Native format includes simulation results (impedance, radiation patterns) if available
- NEC format produces EZNEC Pro2+ v7.0-compatible .nec files
- The server does not persist anything to disk — the consuming application manages storage

**Prerequisite:** `create_antenna_model` must be called first.

---

### `load_model`

Load an antenna model from native JSON or NEC2 card deck format.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `format` | string | Yes | `"native"` or `"nec"` |
| `content` | string | Yes | The serialized model content to parse (max 5MB native, 1MB NEC) |

**Returns:** Model metadata (wire count, source count, load count, ground type, total segments).

**Behavior:**
- Replaces any existing model (atomic state replacement)
- Native format: restores simulation results if present; stores metadata for future `save_model` calls
- NEC format: clears simulation results; stores comments from CM cards
- On failure: existing model and results are preserved unchanged

**Prerequisite:** None — can be called at any time.

---

### `get_beamwidth`

Compute antenna beamwidth from existing radiation pattern data.

**Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `frequency_mhz` | float | — | Frequency to analyze. Auto-selects when only one frequency has pattern data. |
| `plane` | string | "both" | Which plane(s): "E", "H", or "both" |
| `threshold_db` | float | 3.0 | Gain drop in dB from peak (> 0, ≤ 40) |

**Returns:** For each requested plane:
- `beamwidth_deg` — Angular width of the main lobe
- `beam_center_deg` — Center direction of the main lobe
- `peak_gain_dbi` — Peak gain value

**Prerequisite:** `run_simulation` + `get_radiation_pattern` at the target frequency.

---

### `plot_impedance`

Generate impedance-related plots from simulation results.

**Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `plot_type` | string | — | `"swr_vs_freq"`, `"smith_chart"`, or `"z_vs_freq"` |
| `format` | string | "svg" | Output format: `"svg"` or `"png"` |
| `reference_impedance` | float | 50.0 | Reference impedance (ohms, positive) |
| `width` | int | 800 | Image width in pixels (100–2000) |
| `height` | int | 600 | Image height in pixels (100–2000) |

**Returns:**
- `image_base64` — Base64-encoded SVG or PNG
- `mime_type` — MIME type string
- `width_px`, `height_px` — Actual image dimensions

**SWR plot uses a logarithmic Y-axis** starting at 1.0. Min SWR is annotated on the X-axis when within the sweep; an info box is shown when the optimum is outside the simulated range.

**Prerequisite:** `run_simulation` (≥2 frequency points for meaningful plots).

---

### `plot_radiation_pattern`

Generate radiation pattern plots from simulation results.

**Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `plot_type` | string | — | `"polar"`, `"rectangular"`, or `"3d_surface"` |
| `frequency_mhz` | float | — | Frequency to plot. Auto-selects when only one exists. |
| `plane` | string | "both" | Cut plane for 2D: "E", "H", or "both". Ignored for 3D. |
| `format` | string | "svg" | Output format for 2D: "svg" or "png". Ignored for 3D. |
| `width` | int | 800 | Image width in pixels (100–2000). Ignored for 3D. |
| `height` | int | 600 | Image height in pixels (100–2000). Ignored for 3D. |

**Returns:**
- 2D: `image_base64`, `mime_type`, `width_px`, `height_px`
- 3D: `html_content` — Self-contained HTML with embedded Plotly.js (rotatable/zoomable)

**3D surface details:**
- Normalized linear power gain (peak=1.0, min=0.01 for nulls)
- Colored by dBi gain magnitude
- EZNEC-style "balloon" display

**Prerequisite:** `run_simulation` + `get_radiation_pattern` at the target frequency.

---

### `plot_geometry`

Generate an interactive 3D visualization of the antenna wire structure.

**Parameters:** None required. Operates on the current model state.

**Returns:**
- `html_content` — Self-contained HTML with Plotly.js embedded inline (no CDN dependency)
- `content_type` — `"text/html"`

**Visualization includes:**
- Wire elements as 3D line segments at their actual coordinates
- Feed point markers at excitation source locations
- Labeled X, Y, Z axes with tick marks in meters
- Semi-transparent ground plane at z=0 (when ground type is "perfect" or "real")
- Camera auto-frames the entire antenna based on bounding box diagonal

**Prerequisite:** `create_antenna_model` must be called first. No simulation required.

---

### `optimize_antenna`

Iteratively adjust one antenna parameter to meet a target metric.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `parameter` | object | Yes | What to vary: `wire_index`, `property`, `bounds` |
| `target` | object | Yes | Goal: `metric`, `frequency_mhz`, optional `threshold`, `target_real`, `target_imag` |
| `tolerance` | float | No | Convergence criterion in meters (default 0.001) |
| `max_iterations` | int | No | Max simulation evaluations (1–500, default 50) |

**Parameter object:**

| Field | Type | Description |
|-------|------|-------------|
| `wire_index` | int | 0-based wire to modify |
| `property` | string | One of: "length", "height", "x1", "y1", "z1", "x2", "y2", "z2" |
| `bounds` | [float, float] | Min/max values in meters (min < max) |

**Target object:**

| Field | Type | Description |
|-------|------|-------------|
| `metric` | string | "min_swr", "max_gain", or "target_impedance" |
| `frequency_mhz` | float | Frequency for evaluation (positive) |
| `threshold` | float | Optional goal satisfaction threshold |
| `target_real` | float | Required for "target_impedance" — target resistance |
| `target_imag` | float | Required for "target_impedance" — target reactance |

**Returns:**
- `optimal_value` — Best parameter value found
- `achieved_metric` — Metric value at optimum
- `iterations` — Number of evaluations performed
- `converged` — Whether tolerance was reached
- `goal_satisfied` — Whether threshold was met (if specified)
- `warnings` — Any solver warnings encountered

**Behavior:**
- Uses golden section search (no scipy dependency)
- Leaves model in optimal state after completion
- Failed simulations receive penalty values (search continues)

**Prerequisite:** `create_antenna_model` must be called first.

---

## Workflow

The typical workflow is:

```
1. create_antenna_model  →  defines geometry
   — OR —
   load_model            →  loads from saved content (native JSON or .nec file)
2. plot_geometry         →  visualize the wire layout (optional, no simulation needed)
3. run_simulation        →  solves at frequencies
4. get_impedance         →  impedance / SWR results
   get_radiation_pattern →  far-field gain results
   get_beamwidth         →  beamwidth in E/H planes
5. plot_impedance        →  SWR curve, Smith chart, or Z plot
   plot_radiation_pattern → polar, rectangular, or 3D pattern plot
6. optimize_antenna      →  tune a parameter to meet a goal
7. save_model            →  serialize for storage or export (optional)
```

Steps 2–7 can be called in any order or repeated. `plot_geometry` only requires a model (no simulation). Calling `create_antenna_model` or `load_model` again replaces the current model and clears all results (unless loading native format with embedded results).

## Units

| Quantity | Unit |
|----------|------|
| Wire dimensions | meters |
| Wire radius | meters |
| Frequency | MHz |
| Gain | dBi |
| Angles | degrees |
| Impedance | ohms |
| SWR | dimensionless (≥ 1.0) |
| Conductivity | S/m |

## Design Guidelines for LLM System Prompts

When building an LLM-based system around this server, include these in your system prompt:

- Half-wave dipole length ≈ 143/f(MHz) meters
- Quarter-wave monopole length ≈ 71.5/f(MHz) meters
- Use at least 10 segments per half-wavelength for accuracy (minimum 7 per wire)
- Typical wire radius: 0.001 m (~2mm diameter wire)
- Average ground: conductivity 0.005 S/m, dielectric constant 13
- Good ground: conductivity 0.03 S/m, dielectric constant 20
- Check SWR < 2:1 across desired bandwidth for a good match
- Feed point is usually at the center segment: `segment_index = (segments + 1) // 2`

### Architecture Notes for Consuming App

- **PlotRenderer abstraction**: All rendering goes through a protocol interface. The consuming app never sees matplotlib/plotly directly. Backends are swappable via factory.
- **Watermark support**: Optional server-level configuration via environment variables. Applied consistently to all plot outputs when enabled.
- **Antenna templates are YOUR job**: The MCP server does not provide templates. The AI agent in AntennaLab.app computes wire coordinates from design formulas and calls `create_antenna_model`. Template definitions belong in the app's knowledgebase/database.
- **Optimizer finds local optima**: Golden section search assumes unimodality within the bracket. The AI agent should set bounds that bracket the expected optimum using domain knowledge.
- **Pattern data lifecycle**: `get_beamwidth` and `plot_radiation_pattern` require a prior `get_radiation_pattern` call at the target frequency. Pattern data is generated on demand, not automatically by `run_simulation`.

## Error Handling

All errors return `{"success": false, "error": "..."}` with a human-readable message. Common errors:

| Error | Cause |
|-------|-------|
| "No antenna model exists" | Tool called before `create_antenna_model` |
| "No simulation results available" | `get_impedance`/`get_radiation_pattern` called before `run_simulation` |
| "No radiation pattern data available" | `get_beamwidth`/`plot_radiation_pattern` called before `get_radiation_pattern` |
| "wire_index out of range" | Source or load references a wire that doesn't exist |
| "segment_index exceeds wire's segment count" | Source or load references a segment beyond the wire's length |
| "Exactly one of single_mhz, list_mhz, or sweep must be provided" | Zero or multiple frequency specs given |
| "Metadata required: no metadata provided and none stored in state" | `save_model` native without metadata and no prior load |
| "Content exceeds maximum size" | `load_model` content exceeds 5MB (native) or 1MB (NEC) |
| "JSON parsing error: ..." | `load_model` native with malformed JSON |
| "Unsupported schema version: ..." | `load_model` native with unknown version |
| "NEC parsing errors: [...]" | `load_model` NEC with invalid card deck |

## Session Model

The server is **stateful** — it holds one antenna model and one set of simulation results in memory. This means:

- Each client session should have its own server process
- State is lost when the process exits
- Calling `create_antenna_model` or `load_model` replaces any existing model
- `load_model` with native format can restore previous simulation results
- The server never writes to disk — the consuming application manages persistence

For multi-user deployments, spawn one `python -m nec2_mcp_server` process per active session.

## License

GPLv2 (inherited from PyNEC/NEC2++). The copyleft obligations depend on your deployment model and distribution method. Consult legal counsel for your specific use case.

---

## Example: Half-Wave Dipole at 146 MHz

```json
// Step 1: Create model
{
  "wires": [
    {"x1": -0.49, "y1": 0, "z1": 10, "x2": 0.49, "y2": 0, "z2": 10,
     "segments": 21, "radius": 0.001}
  ],
  "sources": [{"wire_index": 0, "segment_index": 11}],
  "ground": {"type": "real", "conductivity": 0.005, "dielectric_constant": 13}
}

// Step 2: Run simulation
{"sweep": {"start_mhz": 140, "stop_mhz": 150, "step_mhz": 0.5}}

// Step 3: Get impedance
{"reference_impedance": 50}

// Step 4: Get radiation pattern
{"azimuth": {"start_deg": 0, "stop_deg": 360, "step_deg": 5},
 "elevation": {"start_deg": 0, "stop_deg": 90, "step_deg": 5}}

// Step 5: Plot SWR curve
{"plot_type": "swr_vs_freq", "format": "svg", "reference_impedance": 50}

// Step 6: Plot 3D radiation pattern
{"plot_type": "3d_surface"}

// Step 7: Optimize dipole length for minimum SWR
{"parameter": {"wire_index": 0, "property": "length", "bounds": [0.8, 1.1]},
 "target": {"metric": "min_swr", "frequency_mhz": 146, "threshold": 1.5}}
```
