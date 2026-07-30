# get_impedance

Retrieve feed-point impedance and SWR data from a completed simulation.

## Purpose

Returns complex impedance (R + jX), SWR relative to a reference impedance, minimum SWR frequency, and 2:1 SWR bandwidth when applicable. Works with single-frequency or multi-frequency simulation results.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `reference_impedance` | float | No | 50.0 | Reference impedance in ohms for SWR calculation. Must be positive and finite. Supports 75 for different coax types. |

> **Note:** `run_simulation` also accepts a `reference_impedance_ohms` parameter that includes SWR in simulation results directly. Use `get_impedance` when you need to recalculate SWR against a different reference impedance without re-running the simulation.

## Preconditions

- A simulation must have been run (call `run_simulation` first).

## Response

Success (multi-frequency):
```json
{
  "success": true,
  "data": {
    "impedance_data": [
      {"frequency_mhz": 144.0, "resistance_ohms": 48.2, "reactance_ohms": -15.3, "swr": 1.42},
      {"frequency_mhz": 145.0, "resistance_ohms": 50.1, "reactance_ohms": -5.2, "swr": 1.11},
      {"frequency_mhz": 146.0, "resistance_ohms": 52.0, "reactance_ohms": 0.5, "swr": 1.04}
    ],
    "reference_impedance_ohms": 50.0,
    "min_swr": 1.04,
    "min_swr_frequency_mhz": 146.0,
    "bandwidth_2to1_mhz": {"low": 143.5, "high": 148.5, "width": 5.0}
  }
}
```

Error:
```json
{
  "success": false,
  "error": "No simulation results available. Call run_simulation first."
}
```

## Example Call

```json
{"reference_impedance": 75.0}
```

## Limitations

- Only returns data for the most recent simulation run.
- Bandwidth edges are computed via linear interpolation between frequency points; accuracy depends on sweep resolution.
- Does not run a new simulation — only reads existing results.
