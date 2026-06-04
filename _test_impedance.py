"""Test script for impedance plot rendering."""
import sys
sys.path.insert(0, r'p:\Kiro\NEC2_MCP_Server\src')

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.watermark import WatermarkConfig

r = MatplotlibRenderer()

# Test 1: SVG without watermark
result = r.render_impedance_plot(
    [140.0, 142.0, 144.0, 146.0, 148.0, 150.0],
    [50.0, 55.0, 72.0, 60.0, 45.0, 40.0],
    [-10.0, -5.0, 0.5, 8.0, 15.0, 20.0],
    'svg',
)
svg_content = result.image_bytes.decode('utf-8')
print(f"Test 1 - SVG no watermark:")
print(f"  mime: {result.mime_type}")
print(f"  size: {len(result.image_bytes)}")
print(f"  width: {result.width_px}, height: {result.height_px}")
print(f"  Has R label: {'Resistance (R)' in svg_content}")
print(f"  Has X label: {'Reactance (X)' in svg_content}")
print(f"  Has freq label: {'Frequency (MHz)' in svg_content}")
print(f"  Has impedance label: {'Impedance' in svg_content}")
print(f"  Dimensions valid: {200 <= result.width_px <= 4096 and 200 <= result.height_px <= 4096}")
print()

# Test 2: PNG without watermark
result_png = r.render_impedance_plot(
    [140.0, 145.0, 150.0],
    [50.0, 72.0, 45.0],
    [-10.0, 0.5, 15.0],
    'png',
)
print(f"Test 2 - PNG no watermark:")
print(f"  mime: {result_png.mime_type}")
print(f"  size: {len(result_png.image_bytes)}")
print(f"  width: {result_png.width_px}, height: {result_png.height_px}")
print(f"  Starts with PNG header: {result_png.image_bytes[:4] == b'\\x89PNG'}")
print()

# Test 3: SVG with watermark
wm = WatermarkConfig(text='NEC2 MCP Server', opacity=0.15, position='bottom_right')
result_wm = r.render_impedance_plot(
    [140.0, 142.0, 144.0, 146.0, 148.0, 150.0],
    [50.0, 55.0, 72.0, 60.0, 45.0, 40.0],
    [-10.0, -5.0, 0.5, 8.0, 15.0, 20.0],
    'svg',
    watermark=wm,
)
svg_wm = result_wm.image_bytes.decode('utf-8')
print(f"Test 3 - SVG with watermark:")
print(f"  mime: {result_wm.mime_type}")
print(f"  Watermark text present: {'NEC2 MCP Server' in svg_wm}")
print()

# Test 4: SVG without watermark should NOT contain watermark text
print(f"Test 4 - No watermark when not configured:")
print(f"  Watermark text absent: {'NEC2 MCP Server' not in svg_content}")
print()

# Test 5: Verify distinct line styles in SVG (solid vs dashed)
print(f"Test 5 - Line styles:")
# In matplotlib SVG, dashed lines show up as stroke-dasharray
has_dashed = 'stroke-dasharray' in svg_content or 'dashed' in svg_content.lower()
print(f"  Has dashed line style in SVG: {has_dashed}")

print("\nAll tests passed!" if all([
    result.mime_type == 'image/svg+xml',
    result_png.mime_type == 'image/png',
    'Resistance (R)' in svg_content,
    'Reactance (X)' in svg_content,
    'Frequency (MHz)' in svg_content,
    'Impedance' in svg_content,
    'NEC2 MCP Server' in svg_wm,
    'NEC2 MCP Server' not in svg_content,
    200 <= result.width_px <= 4096,
    200 <= result.height_px <= 4096,
]) else "\nSome tests FAILED!")
