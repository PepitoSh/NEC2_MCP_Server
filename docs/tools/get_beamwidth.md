# get_beamwidth

Compute antenna beamwidth from existing radiation pattern data.

## Purpose

Calculates the angular width of the main lobe at a specified threshold below peak gain, in the E-plane, H-plane, or both. Useful for characterizing antenna directivity.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `frequency_mhz` | float | No | auto-select if single freq | Frequency to analyze (positive) |
| `plane` | string | No | `"both"` | Cut plane: `"E"`, `"H"`, or `"both"` |
| `threshold_db` | float | No | 3.0 | Gain drop in dB from peak that defines beamwidth edges (> 0, <= 40) |

## Preconditions

- A simulation must have been run.
- Radiation pattern data must exist for the target frequency (call `get_radiation_pattern` first).
- If pattern data exists for only one frequency and `frequency_mhz` is omitted, that frequency is auto-selected.
- If multiple frequencies have pattern data, `frequency_mhz` is required.

## Response

Success (both planes):
```json
{
  "success": true,
  "data": {
    "frequency_mhz": 146.0,
    "e_plane": {
      "beamwidth_deg": 72.5,
      "beam_center_deg": 90.0,
      "peak_gain_dbi": 7.2
    },
    "h_plane": {
      "beamwidth_deg": 85.0,
      "beam_center_deg": 0.0,
      "peak_gain_dbi": 7.2
    }
  }
}
```

Error:
```json
{
  "success": false,
  "error": "No radiation pattern data available. Call get_radiation_pattern first."
}
```

## Example Call

```json
{
  "frequency_mhz": 146.0,
  "plane": "E",
  "threshold_db": 3.0
}
```

## Limitations

- Does not run a new simulation — only analyzes existing pattern data.
- Beamwidth computation uses interpolation between angular data points; accuracy depends on the step size used in `get_radiation_pattern`.
- For very narrow beams, use a smaller angular step in the pattern data.
- `threshold_db` must be between 0 (exclusive) and 40 (inclusive).
