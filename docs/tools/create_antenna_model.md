# create_antenna_model

Create a wire antenna model for NEC2 simulation.

## Purpose

Defines antenna geometry with wires, excitation sources, optional loads, and optional ground configuration. Replaces any existing model in the server's state.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `wires` | array of objects | Yes | — | Wire element definitions (1–2000 wires) |
| `sources` | array of objects | Yes | — | Excitation source definitions (at least 1) |
| `loads` | array of objects | No | `null` | Optional impedance loading elements |
| `ground` | object | No | `null` | Optional ground plane model |

### Wire Object Schema

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `x1` | float | finite, magnitude < 1e100 | Start X coordinate (meters) |
| `y1` | float | finite, magnitude < 1e100 | Start Y coordinate (meters) |
| `z1` | float | finite, magnitude < 1e100 | Start Z coordinate (meters) |
| `x2` | float | finite, magnitude < 1e100 | End X coordinate (meters) |
| `y2` | float | finite, magnitude < 1e100 | End Y coordinate (meters) |
| `z2` | float | finite, magnitude < 1e100 | End Z coordinate (meters) |
| `segments` | int | 1–2000 | Number of segments for this wire |
| `radius` | float | positive, finite | Wire radius in meters |

- The wire must have non-zero length (start and end points cannot be identical).

### Source Object Schema

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `wire_index` | int | >= 0, must reference valid wire | 0-based index into the wires array |
| `segment_index` | int | >= 1, must not exceed wire's segment count | 1-based segment on the wire |
| `voltage_real` | float | finite | Real part of voltage (default 1.0) |
| `voltage_imag` | float | finite | Imaginary part of voltage (default 0.0) |

### Load Object Schema

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `wire_index` | int | >= 0, must reference valid wire | 0-based index into the wires array |
| `segment_index` | int | >= 1, must not exceed wire's segment count | 1-based segment on the wire |
| `resistance` | float | finite | Resistance in ohms (default 0.0) |
| `inductance` | float | finite | Inductance in henries (default 0.0) |
| `capacitance` | float | finite | Capacitance in farads (default 0.0) |

### Ground Object Schema

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `type` | string | `"free_space"`, `"perfect"`, or `"real"` | Ground model type |
| `conductivity` | float | positive, required for `"real"` | Ground conductivity (S/m) |
| `dielectric_constant` | float | >= 1.0, required for `"real"` | Relative permittivity |

## Response

Success:
```json
{
  "success": true,
  "data": {
    "wire_count": 3,
    "source_count": 1,
    "load_count": 0,
    "ground_type": "free_space"
  }
}
```

Error:
```json
{
  "success": false,
  "error": "Description of what went wrong"
}
```

## Example Call

```json
{
  "wires": [
    {"x1": 0, "y1": -0.5, "z1": 10, "x2": 0, "y2": 0.5, "z2": 10, "segments": 21, "radius": 0.001}
  ],
  "sources": [
    {"wire_index": 0, "segment_index": 11}
  ],
  "ground": {"type": "free_space"}
}
```

## Limitations

- Maximum 2000 wires per model.
- All coordinates must have magnitude < 1e100 (NEC2 format compatibility).
- Replaces any previously created model — only one model exists at a time.
- Does not persist the model; use `save_model` for serialization.
