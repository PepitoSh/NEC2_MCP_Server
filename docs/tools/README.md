# NEC2 MCP Server — Tool Reference

This directory contains documentation for all 13 tools exposed by the NEC2 MCP Server.

## Tools

### Core Modeling

| Tool | Description |
|------|-------------|
| [create_antenna_model](create_antenna_model.md) | Define antenna geometry with wires, sources, loads, and ground |
| [load_model](load_model.md) | Load a model from native JSON or NEC2 card deck format |
| [save_model](save_model.md) | Serialize the current model to JSON or NEC2 format |
| [reset_model](reset_model.md) | Reset server to empty state, freeing all native resources |

### Simulation

| Tool | Description |
|------|-------------|
| [run_simulation](run_simulation.md) | Execute NEC2 solver at specified frequencies |

### Data Retrieval

| Tool | Description |
|------|-------------|
| [get_impedance](get_impedance.md) | Retrieve feed-point impedance and SWR data |
| [get_radiation_pattern](get_radiation_pattern.md) | Compute far-field radiation pattern with structured spherical data |
| [get_beamwidth](get_beamwidth.md) | Compute beamwidth from existing pattern data |
| [get_geometry_data](get_geometry_data.md) | Structured JSON geometry for client-side 3D rendering |

### Visualization

| Tool | Description |
|------|-------------|
| [plot_impedance](plot_impedance.md) | Generate SWR, Smith chart, or Z vs freq plots (SVG/PNG) |
| [plot_radiation_pattern](plot_radiation_pattern.md) | Generate polar, rectangular, or 3D pattern plots |
| [plot_geometry](plot_geometry.md) | Interactive 3D wire geometry visualization (HTML) |

### Optimization

| Tool | Description |
|------|-------------|
| [optimize_antenna](optimize_antenna.md) | Single-parameter optimizer (golden section search) |

### Server Configuration

| Topic | Description |
|-------|-------------|
| [Watermark](watermark.md) | Server-level watermark via environment variables (applies to all plot tools) |

## Typical Workflow

```
create_antenna_model  →  run_simulation  →  get_impedance
                                         →  get_radiation_pattern  →  get_beamwidth
                                         →  plot_impedance
                                         →  plot_radiation_pattern
                                         →  optimize_antenna (iterate)
                     →  plot_geometry (anytime after model creation)
                     →  get_geometry_data (anytime after model creation)
                     →  save_model (anytime after model creation)
                     →  reset_model (between sessions / pool reclaim)
```

## Response Envelope

All tools return a consistent JSON envelope:

```json
{"success": true, "data": { ... }}
```
or
```json
{"success": false, "error": "Human-readable error message"}
```

## Common Preconditions

| Requires | Tools |
|----------|-------|
| Model exists | All except `load_model`, `reset_model` |
| Simulation run | `get_impedance`, `get_radiation_pattern`, `plot_impedance`, `optimize_antenna` |
| Pattern data | `get_beamwidth`, `plot_radiation_pattern` |
| At least 2 freq points | `plot_impedance` |
| No simulation needed | `plot_geometry`, `get_geometry_data`, `save_model` |
