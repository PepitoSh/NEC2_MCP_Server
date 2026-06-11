# optimize_antenna

Optimize a single antenna parameter against a target metric.

## Purpose

Iteratively adjusts one geometric property of one wire to minimize SWR, maximize gain, or reach a target impedance. Uses golden section search to find the optimal value within specified bounds.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `parameter` | object | Yes | — | Specifies what to vary |
| `target` | object | Yes | — | Specifies the optimization goal |
| `tolerance` | float | No | 0.001 | Convergence criterion in meters (positive) |
| `max_iterations` | int | No | 50 | Maximum simulation evaluations (1–500) |

### Parameter Object Schema

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `wire_index` | int | >= 0, must reference valid wire | 0-based index of the wire to modify |
| `property` | string | See table below | Which geometric property to vary |
| `bounds` | [float, float] | min < max, both finite | Search range [min, max] in meters |

### Available Properties

| Property | Behavior |
|----------|----------|
| `length` | Scales wire symmetrically around its midpoint to target total length |
| `height` | Shifts wire vertically so midpoint Z equals the target value |
| `x1` | Sets the X coordinate of endpoint 1 directly |
| `y1` | Sets the Y coordinate of endpoint 1 directly |
| `z1` | Sets the Z coordinate of endpoint 1 directly |
| `x2` | Sets the X coordinate of endpoint 2 directly |
| `y2` | Sets the Y coordinate of endpoint 2 directly |
| `z2` | Sets the Z coordinate of endpoint 2 directly |

### Target Object Schema

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `metric` | string | `"min_swr"`, `"max_gain"`, or `"target_impedance"` | Optimization objective |
| `frequency_mhz` | float | positive, finite | Frequency at which to evaluate |
| `threshold` | float | optional | Goal satisfaction threshold |
| `target_real` | float | required for `target_impedance` | Desired resistance in ohms |
| `target_imag` | float | required for `target_impedance` | Desired reactance in ohms |

### Threshold Semantics

| Metric | Goal Satisfied When |
|--------|-------------------|
| `min_swr` | achieved SWR <= threshold (threshold must be > 1.0) |
| `max_gain` | achieved gain >= threshold |
| `target_impedance` | impedance distance <= threshold (threshold must be >= 0.0) |

## Preconditions

- A model must exist (created via `create_antenna_model`).
- PyNEC must be installed.
- `wire_index` must be within the model's wire count.

## Response

Success:
```json
{
  "success": true,
  "data": {
    "optimal_value": 1.023,
    "achieved_metric": 1.15,
    "iterations": 28,
    "converged": true,
    "goal_satisfied": true,
    "warnings": []
  }
}
```

Error:
```json
{
  "success": false,
  "error": "wire_index 5 is out of range. Valid range is 0 to 2 (3 wires in model)."
}
```

## Example Calls

Minimize SWR by varying driven element length:
```json
{
  "parameter": {
    "wire_index": 0,
    "property": "length",
    "bounds": [0.9, 1.1]
  },
  "target": {
    "metric": "min_swr",
    "frequency_mhz": 146.0,
    "threshold": 1.5
  }
}
```

Maximize gain by varying director position:
```json
{
  "parameter": {
    "wire_index": 2,
    "property": "x1",
    "bounds": [0.3, 0.8]
  },
  "target": {
    "metric": "max_gain",
    "frequency_mhz": 146.0
  },
  "max_iterations": 100
}
```

Target 50+j0 impedance:
```json
{
  "parameter": {
    "wire_index": 0,
    "property": "length",
    "bounds": [0.8, 1.2]
  },
  "target": {
    "metric": "target_impedance",
    "frequency_mhz": 146.0,
    "target_real": 50.0,
    "target_imag": 0.0,
    "threshold": 5.0
  }
}
```

## Workflow for Multi-Element Antennas (Yagi, Quad)

The optimizer varies **one parameter on one wire** per call. For multi-element designs:

1. Optimize driven element length for `min_swr` at center frequency.
2. Optimize director length (or position) for `max_gain`.
3. Optimize reflector spacing for best front-to-back ratio.
4. Iterate as needed — changing one element affects others.

Each step is a separate `optimize_antenna` call with a different `wire_index` and/or `property`.

## Limitations

- **Single parameter only** — cannot co-optimize multiple parameters simultaneously.
- **Single wire only** — cannot vary the same property on multiple wires in one call.
- Uses golden section search, which assumes a unimodal objective. Multi-modal objectives may converge to a local optimum.
- Each iteration runs a full NEC2 simulation, so high `max_iterations` values increase execution time.
- After optimization, the model is left in the optimal state (re-simulated at the optimal value).
- If all simulations within bounds fail, returns an error.
