# get_radiation_pattern

Retrieve far-field radiation pattern from a completed simulation.

## Purpose

Computes and returns structured spherical radiation pattern data with gain in both dBi and linear scale. Returns pre-computed E-plane and H-plane cuts for 2D polar plots, plus a summary object with key metrics. Pattern data is stored in server state for subsequent use by `plot_radiation_pattern` and `get_beamwidth`.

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
- Total angular points (azimuth × elevation) must not exceed 100,000.
- Use step 2° for full-sphere coverage with ~16K points (recommended for 3D rendering).

### Coordinate Convention

- **Theta** = elevation angle from Z-axis (NEC2 convention). 0° = zenith, 90° = horizon, 180° = nadir.
- **Phi** = azimuth angle from X-axis. 0° = +X direction, 90° = +Y direction.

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
    "pattern": [
      {
        "theta_deg": 0.0,
        "phi_deg": 0.0,
        "gain_dbi": -5.2,
        "gain_linear": 0.302
      },
      {
        "theta_deg": 0.0,
        "phi_deg": 2.0,
        "gain_dbi": -4.8,
        "gain_linear": 0.331
      }
    ],
    "e_plane_cut": [
      {"theta_deg": 0.0, "gain_dbi": -5.2, "gain_linear": 0.302},
      {"theta_deg": 2.0, "gain_dbi": -3.1, "gain_linear": 0.490}
    ],
    "h_plane_cut": [
      {"phi_deg": 0.0, "gain_dbi": 7.2, "gain_linear": 5.248},
      {"phi_deg": 2.0, "gain_dbi": 7.1, "gain_linear": 5.129}
    ],
    "summary": {
      "max_gain_dbi": 7.2,
      "max_gain_direction": {
        "theta_deg": 90.0,
        "phi_deg": 0.0
      },
      "front_to_back_ratio_db": 12.5,
      "e_plane_beamwidth_deg": 65.2,
      "h_plane_beamwidth_deg": 78.4,
      "estimated_efficiency": 0.98
    },
    "max_gain": {
      "gain_dbi": 7.2,
      "azimuth_deg": 0.0,
      "elevation_deg": 90.0
    }
  }
}
```

### Response Fields

| Field | Description |
|-------|-------------|
| `pattern` | Full array of `{theta_deg, phi_deg, gain_dbi, gain_linear}` for every grid point |
| `e_plane_cut` | Elevation sweep at azimuth of max gain. Array of `{theta_deg, gain_dbi, gain_linear}` |
| `h_plane_cut` | Azimuth sweep at elevation of max gain. Array of `{phi_deg, gain_dbi, gain_linear}` |
| `summary` | Pre-computed metrics (see below) |
| `max_gain` | Backward-compatible max gain object |

### Summary Object

| Field | Always Present | Description |
|-------|---------------|-------------|
| `max_gain_dbi` | Yes | Peak gain in dBi |
| `max_gain_direction` | Yes | `{theta_deg, phi_deg}` of peak gain |
| `front_to_back_ratio_db` | No | F/B ratio in dB (only if ≥ 3 dB and opposite point exists) |
| `e_plane_beamwidth_deg` | No | -3dB beamwidth in E-plane (if computable) |
| `h_plane_beamwidth_deg` | No | -3dB beamwidth in H-plane (if computable) |
| `estimated_efficiency` | No | Radiation efficiency estimate 0.0–1.0 (if full sphere available) |

### gain_linear

The `gain_linear` field is computed as `10^(gain_dbi / 10)`. This is critical for 3D surface rendering where the radius in each direction must be proportional to linear power gain — using dBi directly as a radius would produce incorrect shapes.

Error:
```json
{
  "success": false,
  "error": "No simulation results available. Call run_simulation first."
}
```

## Example Calls

Full sphere at 2° steps (~16K points, recommended for 3D rendering):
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

E-plane only (elevation sweep at fixed azimuth):
```json
{
  "azimuth": {"start_deg": 0, "stop_deg": 0, "step_deg": 1},
  "elevation": {"start_deg": 0, "stop_deg": 180, "step_deg": 1}
}
```

## Limitations

- Requires PyNEC for the far-field computation.
- Only computes pattern for one frequency per call.
- Pattern data is stored in state; calling again for the same frequency replaces previous data.
- Step size must be >= 1.0°.
- Total points capped at 100,000.
- If only one frequency was simulated, `frequency_mhz` may be omitted (auto-selected).
- Efficiency estimate requires near-full-sphere coverage to be accurate.
