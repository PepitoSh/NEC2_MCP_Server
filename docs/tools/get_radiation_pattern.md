# get_radiation_pattern

Retrieve far-field radiation pattern from a completed simulation.

## Purpose

Computes and returns gain values in dBi for the requested angular range, along with maximum gain direction and front-to-back ratio. The pattern data is stored in server state for subsequent use by `plot_radiation_pattern` and `get_beamwidth`.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `azimuth` | object | No | 0–360°, step 5° | Angular range for azimuth (phi) |
| `elevation` | object | No | 0–180°, step 5° | Angular range for elevation (theta) |
| `frequency_mhz` | float | No | auto-select if single freq | Frequency to compute pattern for |

### Angular Range Object Schema

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `start_deg` | float | finite | Start angle in degrees |
| `stop_deg` | float | finite | Stop angle in degrees |
| `step_deg` | float | >= 1.0 | Step size in degrees |

- Azimuth: valid range is 0–360°.
- Elevation: valid range is 0–180°.
- Total angular points (azimuth × elevation) must not be excessive.

## Preconditions

- A simulation must have been run (call `run_simulation` first).
- If multiple frequencies were simulated, `frequency_mhz` must be specified.

## Response

Success:
```json
{
  "success": true,
  "data": {
    "frequency_mhz": 146.0,
    "pattern_points": [
      {"theta_deg": 0.0, "phi_deg": 0.0, "gain_dbi": -5.2},
      {"theta_deg": 0.0, "phi_deg": 5.0, "gain_dbi": -4.8},
      ...
    ],
    "max_gain_dbi": 7.2,
    "max_gain_theta_deg": 90.0,
    "max_gain_phi_deg": 0.0,
    "front_to_back_ratio_db": 12.5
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

Custom angular range:
```json
{
  "azimuth": {"start_deg": 0, "stop_deg": 360, "step_deg": 2},
  "elevation": {"start_deg": 0, "stop_deg": 180, "step_deg": 2},
  "frequency_mhz": 146.0
}
```

Default (full sphere, 5° steps):
```json
{}
```

## Limitations

- Requires PyNEC for the far-field computation.
- Only computes pattern for one frequency per call.
- Pattern data is stored in state; calling again for the same frequency replaces previous data.
- Step size must be >= 1.0°.
- If only one frequency was simulated, `frequency_mhz` may be omitted (auto-selected).
