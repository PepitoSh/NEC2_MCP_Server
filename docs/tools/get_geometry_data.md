# get_geometry_data

Return structured JSON geometry data for the current antenna model.

## Purpose

Provides wire endpoints (meters), radius, segment count, wire type, source positions, ground info, loads, and bounding box as lightweight structured JSON. Designed for client-side 3D rendering (e.g., Three.js) without the overhead of a full Plotly HTML blob (which can be ~5MB).

For interactive HTML visualization with embedded Plotly.js, use [`plot_geometry`](plot_geometry.md) instead.

## Parameters

None. This tool takes no parameters.

## Preconditions

- A model must exist (call `create_antenna_model` or `load_model` first).
- No simulation is required.

## Response

Success:
```json
{
  "success": true,
  "data": {
    "wires": [
      {
        "wire_index": 0,
        "start": {"x": 0.0, "y": -0.5, "z": 2.0},
        "end": {"x": 0.0, "y": 0.5, "z": 2.0},
        "radius_m": 0.001,
        "segments": 11,
        "wire_type": "driven"
      },
      {
        "wire_index": 1,
        "start": {"x": -0.15, "y": -0.55, "z": 2.0},
        "end": {"x": -0.15, "y": 0.55, "z": 2.0},
        "radius_m": 0.001,
        "segments": 11,
        "wire_type": "parasitic"
      }
    ],
    "sources": [
      {
        "wire_index": 0,
        "segment_index": 6,
        "position": {"x": 0.0, "y": 0.0, "z": 2.0},
        "voltage_real": 1.0,
        "voltage_imag": 0.0
      }
    ],
    "loads": [
      {
        "wire_index": 1,
        "segment_index": 6,
        "position": {"x": -0.15, "y": 0.0, "z": 2.0},
        "resistance_ohms": 50.0,
        "inductance_h": 0.0,
        "capacitance_f": 0.0
      }
    ],
    "ground": {
      "type": "real",
      "conductivity": 0.005,
      "dielectric_constant": 13.0
    },
    "bounding_box": {
      "min": {"x": -0.15, "y": -0.55, "z": 2.0},
      "max": {"x": 0.0, "y": 0.55, "z": 2.0}
    },
    "total_segments": 22
  }
}
```

Error:
```json
{
  "success": false,
  "error": "No antenna model exists. Call create_antenna_model first."
}
```

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `wires` | array | Wire definitions with endpoints, geometry, and classification |
| `sources` | array | Excitation sources with 3D positions |
| `loads` | array | Loading elements with 3D positions (empty if none) |
| `ground` | object or null | Ground configuration (null for free space) |
| `bounding_box` | object | Axis-aligned bounding box of all wire endpoints |
| `total_segments` | int | Sum of all wire segment counts |

### Wire Object

| Field | Type | Description |
|-------|------|-------------|
| `wire_index` | int | 0-based wire index |
| `start` | `{x, y, z}` | Wire start point in meters |
| `end` | `{x, y, z}` | Wire end point in meters |
| `radius_m` | float | Wire radius in meters |
| `segments` | int | Number of segments |
| `wire_type` | string | `"driven"` (has a source) or `"parasitic"` (no source) |

### Source Object

| Field | Type | Description |
|-------|------|-------------|
| `wire_index` | int | Wire this source is on (0-based) |
| `segment_index` | int | Segment number on the wire (1-based) |
| `position` | `{x, y, z}` | 3D position of the source (segment center) in meters |
| `voltage_real` | float | Real part of applied voltage |
| `voltage_imag` | float | Imaginary part of applied voltage |

### Load Object

| Field | Type | Description |
|-------|------|-------------|
| `wire_index` | int | Wire this load is on (0-based) |
| `segment_index` | int | Segment number on the wire (1-based) |
| `position` | `{x, y, z}` | 3D position of the load (segment center) in meters |
| `resistance_ohms` | float | Resistance in ohms |
| `inductance_h` | float | Inductance in henries |
| `capacitance_f` | float | Capacitance in farads |

### Ground Object

| Field | Presence | Description |
|-------|----------|-------------|
| `type` | Always | `"free_space"`, `"perfect"`, or `"real"` |
| `conductivity` | Only for "real" | Ground conductivity in S/m |
| `dielectric_constant` | Only for "real" | Relative dielectric constant |

For free space, `ground` is `null`.

## Example Call

```json
{}
```

## Usage with Three.js

The structured data maps directly to Three.js primitives:

1. **Wires** → `CylinderGeometry` or `TubeGeometry` between `start` and `end`, with `radius_m` for thickness.
2. **Sources** → `SphereGeometry` marker at `position` (red).
3. **Loads** → `SphereGeometry` marker at `position` (yellow).
4. **Ground** → `PlaneGeometry` at z=0 when `ground.type` is `"perfect"` or `"real"`.
5. **Bounding box** → Use for camera framing and orbit controls target.
6. **Wire type** → Color coding: driven elements blue/red, parasitic elements gray/green.

## Comparison with plot_geometry

| | `get_geometry_data` | `plot_geometry` |
|-|--------------------:|----------------:|
| Response size | ~1–5 KB | ~3–5 MB |
| Format | Structured JSON | Self-contained HTML |
| Rendering | Client-side (Three.js, etc.) | Embedded Plotly.js |
| Interactivity | Full control | Plotly defaults |
| Dependencies | None (pure data) | Plotly.js (embedded) |

## Limitations

- Wire type classification is binary (`driven`/`parasitic`). More specific labels (reflector, director, radial) require application-level logic based on geometry.
- Source/load positions are computed as the center of the referenced segment via linear interpolation along the wire.
- Does not include simulation data or pattern information.
