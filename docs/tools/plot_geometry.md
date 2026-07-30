# plot_geometry

Generate an interactive 3D visualization of the antenna wire structure.

## Purpose

Renders the current antenna model's wire geometry, feed point locations, and ground plane (if applicable) as a self-contained HTML document with embedded Plotly.js. Useful for visual verification of antenna geometry before simulation.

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
    "html_content": "<!DOCTYPE html><html>...",
    "content_type": "text/html"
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

## Visualization Features

- Wire elements displayed as 3D line segments (blue, labeled by index).
- Feed point locations marked with red circle markers.
- Ground plane shown at z=0 as a semi-transparent surface for "perfect" or "real" ground types (extends 20% beyond wire bounding box).
- Interactive rotation, zoom, and pan via Plotly.js.
- Camera auto-frames the entire model based on bounding box diagonal.
- Axes labeled in meters with `aspectmode="data"` for true proportions.
- Self-contained HTML — Plotly.js is embedded inline (no external CDN dependencies).

## Example Call

```json
{}
```

## Limitations

- Returns self-contained HTML which can be several hundred KB due to embedded Plotly.js.
- Does not show radiation patterns or field intensity — only physical geometry.
- Only visualizes the current model; cannot compare multiple designs side-by-side.
- Not affected by simulation state — purely geometric visualization.
- For lightweight structured data (e.g., Three.js rendering), use [`get_geometry_data`](get_geometry_data.md) instead.
