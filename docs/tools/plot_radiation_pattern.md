# plot_radiation_pattern

Generate a radiation pattern plot from simulation results.

## Purpose

Produces 2D polar or rectangular gain plots (SVG/PNG) or an interactive 3D surface visualization (self-contained HTML). Requires existing radiation pattern data from `get_radiation_pattern`.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `plot_type` | string | Yes | — | `"polar"`, `"rectangular"`, or `"3d_surface"` |
| `frequency_mhz` | float | No | auto-select if single freq | Frequency to plot (positive) |
| `plane` | string | No | `"both"` | Cut plane for 2D: `"E"`, `"H"`, or `"both"`. Ignored for 3D. |
| `format` | string | No | `"svg"` | Output format for 2D: `"svg"` or `"png"`. Ignored for 3D. |
| `width` | int | No | 800 | Image width in pixels (100–2000). Ignored for 3D. |
| `height` | int | No | 600 | Image height in pixels (100–2000). Ignored for 3D. |

### Plot Types

| Type | Output | Description |
|------|--------|-------------|
| `polar` | SVG/PNG (base64) | Polar plot with gain in dBi on radial axis. 40 dB dynamic range below peak. Square aspect. |
| `rectangular` | SVG/PNG (base64) | Cartesian plot: angle (0–360°) on X-axis, gain (dBi) on Y-axis. |
| `3d_surface` | HTML string | Interactive 3D surface with Plotly.js embedded inline (no CDN). Linear power gain as radius, color-coded by dBi. |

### Dimension Behavior

- `polar`: uses the smaller of `width`/`height` to maintain square aspect.
- `rectangular`: uses `width` and `height` directly.
- `3d_surface`: ignores `width`/`height` (Plotly HTML is responsive).

## Preconditions

- A simulation must have been run.
- Radiation pattern data must exist for the target frequency (call `get_radiation_pattern` first).
- For 3D surface: requires at least 4 unique theta values and 4 unique phi values forming a rectangular grid.

## Response

Success (2D):
```json
{
  "success": true,
  "data": {
    "image_base64": "PHN2ZyB4bWxucz0i...",
    "mime_type": "image/svg+xml",
    "dimensions": {
      "width_px": 800,
      "height_px": 600
    }
  }
}
```

Success (3D):
```json
{
  "success": true,
  "data": {
    "html_content": "<!DOCTYPE html><html>...",
    "content_type": "text/html"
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

## Example Calls

Polar E-plane at 16:9:
```json
{
  "plot_type": "polar",
  "frequency_mhz": 146.0,
  "plane": "E",
  "format": "svg",
  "width": 800,
  "height": 450
}
```

3D surface:
```json
{
  "plot_type": "3d_surface",
  "frequency_mhz": 146.0
}
```

## Limitations

- Does not run a simulation — only visualizes existing pattern data.
- 3D surface requires a complete rectangular grid (≥4 theta × ≥4 phi).
- If pattern data exists for multiple frequencies and `frequency_mhz` is omitted, an error is returned listing available frequencies.
- 3D HTML output can be large (several hundred KB) due to embedded Plotly.js.
- Image is returned as base64 (2D) or inline HTML (3D) — not written to disk.
