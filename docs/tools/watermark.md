# Watermark Configuration

Server-level watermark support applied to all generated plot outputs.

## Purpose

Allows the consuming application to brand plot images (radiation patterns, impedance charts, 3D geometry views) with a text string or logo image. The watermark is configured once at server startup via environment variables and applies automatically to every plot tool response.

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `NEC2_WATERMARK_TEXT` | One of text or image | — | Text watermark string (e.g., product name or URL) |
| `NEC2_WATERMARK_IMAGE_BASE64` | One of text or image | — | Base64-encoded PNG image for logo watermark |
| `NEC2_WATERMARK_OPACITY` | No | `0.15` | Opacity (0.05–0.5) |
| `NEC2_WATERMARK_POSITION` | No | `"bottom_right"` | One of: `bottom_right`, `bottom_left`, `top_right`, `top_left`, `center` |
| `NEC2_WATERMARK_FONT_SIZE_PX` | No | `10` | Font size in pixels for text watermarks (must be > 0) |

## Behavior

- Watermarking is **opt-in**. If neither `NEC2_WATERMARK_TEXT` nor `NEC2_WATERMARK_IMAGE_BASE64` is set, no watermark is applied.
- Exactly one of `NEC2_WATERMARK_TEXT` or `NEC2_WATERMARK_IMAGE_BASE64` must be set. Setting both causes the server to exit with code 1.
- Configuration is validated at startup. Invalid values (out-of-range opacity, unknown position, non-integer font size, invalid base64, non-PNG image) cause the server to exit with code 1 and print an error to stderr.
- Once configured, the watermark is injected into every plot produced by `plot_impedance`, `plot_radiation_pattern`, and `plot_geometry`.

## Affected Tools

| Tool | Watermark Applied |
|------|:-----------------:|
| `plot_impedance` | ✓ |
| `plot_radiation_pattern` | ✓ |
| `plot_geometry` | ✓ |
| `save_model` | ✗ |
| `get_impedance` | ✗ |
| `get_radiation_pattern` | ✗ |

## Configuration Example

In your MCP server configuration:

```json
{
  "mcpServers": {
    "nec2-antenna-sim": {
      "command": "uvx",
      "args": ["nec2-mcp-server"],
      "env": {
        "NEC2_WATERMARK_TEXT": "MyAntennaApp",
        "NEC2_WATERMARK_OPACITY": "0.2",
        "NEC2_WATERMARK_POSITION": "bottom_right"
      }
    }
  }
}
```

Image watermark example:

```json
{
  "env": {
    "NEC2_WATERMARK_IMAGE_BASE64": "iVBORw0KGgoAAAANSUhEUg...",
    "NEC2_WATERMARK_OPACITY": "0.15",
    "NEC2_WATERMARK_POSITION": "center"
  }
}
```

## Validation Errors

The server exits with code 1 and prints to stderr if:

- Both `NEC2_WATERMARK_TEXT` and `NEC2_WATERMARK_IMAGE_BASE64` are set
- `NEC2_WATERMARK_OPACITY` is not a valid number or is outside 0.05–0.5
- `NEC2_WATERMARK_POSITION` is not one of the five valid positions
- `NEC2_WATERMARK_FONT_SIZE_PX` is not a positive integer
- `NEC2_WATERMARK_IMAGE_BASE64` is not valid base64 or does not contain a PNG image

## Notes

- The watermark does not appear in raw data responses or saved model files.
- Setting only `NEC2_WATERMARK_OPACITY` or `NEC2_WATERMARK_POSITION` without a text/image source does not enable watermarking.
- Image watermarks must be PNG format. Other formats are rejected at startup.
