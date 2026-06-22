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

Success (normal completion):
```json
{
  "success": true,
  "data": {
    "optimal_value": 1.023,
    "achieved_metric": 1.15,
    "iterations": 28,
    "converged": true,
    "early_stopped": false,
    "goal_satisfied": true,
    "warnings": []
  }
}
```

Success (early-stopped by client):
```json
{
  "success": true,
  "data": {
    "optimal_value": 1.018,
    "achieved_metric": 1.23,
    "iterations": 7,
    "converged": false,
    "early_stopped": true,
    "goal_satisfied": null,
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

### Response Fields

| Field | Type | Description |
|-------|------|-------------|
| `optimal_value` | float | Best parameter value found (meters) |
| `achieved_metric` | float | Metric at the optimal value (SWR, gain in dBi, or impedance distance) |
| `iterations` | int | Number of simulation evaluations performed |
| `converged` | bool | Whether the search interval narrowed below tolerance |
| `early_stopped` | bool | Whether the optimization was stopped early by client signal |
| `goal_satisfied` | bool or null | Whether threshold was met (null if no threshold given) |
| `warnings` | list[str] | Warnings from failed simulation evaluations |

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

## Progress Notifications

During optimization, the server emits MCP progress notifications (`notifications/progress`) after each iteration of the golden section search. This enables the orchestrator to forward real-time progress as SSE events to the frontend.

### Notification Format

Each notification uses the standard MCP progress fields plus a structured JSON `message`:

```json
{
  "jsonrpc": "2.0",
  "method": "notifications/progress",
  "params": {
    "progressToken": "<token-from-request>",
    "progress": 7,
    "total": 50,
    "message": "{\"iteration\":7,\"max_iterations\":50,\"current_best_value\":1.32,\"current_parameter_value\":1.023,\"convergence_gap\":0.045}"
  }
}
```

### Message Fields

| Field | Type | Description |
|-------|------|-------------|
| `iteration` | int | Current iteration number (1-based) |
| `max_iterations` | int | Maximum iterations configured for this run |
| `current_best_value` | float | Best metric value seen so far (SWR, negated gain, or impedance distance) |
| `current_parameter_value` | float | Parameter value evaluated this iteration (meters) |
| `convergence_gap` | float | Current search interval width (meters) |

### Client Requirements

To receive progress notifications, the client must include a `progressToken` in the tool call request `_meta` field. If no token is provided, the optimization still runs but no notifications are emitted.

### Orchestrator Integration

The orchestrator should:
1. Subscribe to progress notifications during the `optimize_antenna` tool call.
2. Parse the `message` JSON string from each notification.
3. Forward as SSE progress events to the frontend for real-time display.

## Early Stop (Cancellation)

The client can stop the optimization before it converges by sending a cancellation signal. When received, the optimizer finishes the current iteration and returns the best result found so far.

### How It Works

1. Client sends a `notifications/cancelled` JSON-RPC notification with the matching `progressToken` from the original request.
2. The server signals the optimizer to stop after completing the current evaluation.
3. The response is returned with `early_stopped: true` and `converged: false`.
4. The model is restored to the best parameter value found up to that point.

### Cancellation Notification Format

```json
{
  "jsonrpc": "2.0",
  "method": "notifications/cancelled",
  "params": {
    "requestId": "<original-request-id>",
    "reason": "User accepted current result"
  }
}
```

### Behavior on Early Stop

- The response uses the same schema as normal completion.
- `early_stopped: true` distinguishes it from natural convergence or max-iteration exhaustion.
- `converged` is always `false` (the interval was not narrowed below tolerance).
- `iterations` reflects the actual number of evaluations performed before stopping.
- The model state is restored to the optimal value found so far (same as normal completion).
- `goal_satisfied` is computed normally against the best achieved metric.

### Use Cases

- **"Good enough" acceptance**: User sees via progress notifications that SWR is already 1.2 after 5 iterations — no need to wait for 50 iterations to converge further.
- **Timeout management**: Orchestrator enforces a wall-clock deadline and cancels if exceeded.
- **Interactive exploration**: Frontend lets users click "Accept" during optimization.

## Limitations

- **Single parameter only** — cannot co-optimize multiple parameters simultaneously.
- **Single wire only** — cannot vary the same property on multiple wires in one call.
- Uses golden section search, which assumes a unimodal objective. Multi-modal objectives may converge to a local optimum.
- Each iteration runs a full NEC2 simulation, so high `max_iterations` values increase execution time.
- After optimization, the model is left in the optimal state (re-simulated at the optimal value).
- If all simulations within bounds fail, returns an error.
