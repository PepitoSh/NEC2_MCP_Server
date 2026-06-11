# plot_impedance

Generate an impedance-related plot from simulation results.

## Purpose

Produces SWR vs frequency, Smith chart, or impedance (R and X) vs frequency plots as SVG or PNG images. Returns the image as a base64-encoded string with MIME type and pixel dimensions.

## Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `plot_type` | string | Yes | — | `"swr_vs_freq"`, `"smith_chart"`, or `"z_vs_freq"` |
| `format` | string | No | `"svg"` | Output format: `"svg"` or `"png"` |
| `reference_impedance` | float | No | 50.0 | Reference impedance in ohms (positive). Used for SWR calculation and Smith chart normalization. |
| `width` | int | No | 800 | Image width in pixels (100–2000) |
| `height` | int | No | 600 | Image height in pixels (100–2000) |

### Plot Types

| Type | Description |
|------|-------------|
| `swr_vs_freq` | SWR on Y-axis vs frequency on X-axis. Includes 2:1 reference line, min SWR marker, and bandwidth edges. |
| `smith_chart` | Impedance locus plotted on a Smith chart with constant-R and constant-X circles. Square aspect ratio. |
| `z_vs_freq` | Resistance (R) and reactance (X) vs frequency as separate traces. Includes X=0 reference line. |

### Dimension Behavior

- For `swr_vs_freq` and `z_vs_freq`: `width` and `height` control the figure directly.
- For `smith_chart`: the smaller of `width`/`height` is used to keep the chart square.

## Preconditions

- A simulation must have been run with at least 2 frequency points.

## Response

Success:
```json
{
  "success": true,
  "data": {
    "image_base64": "PHN2ZyB4bWxucz0i...",
    "mime_type": "image/svg+xml",
    "dimensions": {
      "width_px": 800,
      "height_px": 450
    }
  }
}
```

Error:
```json
{
  "success": false,
  "error": "At least 2 frequency points are required for plotting."
}
```

## Example Calls

SWR plot at 16:9 aspect ratio:
```json
{
  "plot_type": "swr_vs_freq",
  "format": "svg",
  "width": 800,
  "height": 450
}
```

Smith chart with 75Ω reference:
```json
{
  "plot_type": "smith_chart",
  "reference_impedance": 75.0,
  "format": "png"
}
```

## Limitations

- Requires at least 2 frequency points in the simulation results.
- Does not run a new simulation — only reads existing impedance data.
- SVG output uses `bbox_inches="tight"` which may slightly adjust final dimensions.
- Image is returned as base64 — not written to disk.
