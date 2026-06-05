# Feature: analysis-visualization, Property 23: 3D Watermark as Fixed Overlay
"""Property-based test: When watermark is configured, the 3D HTML output contains
a fixed-position div with the watermark text or image.

**Validates: Requirements 8.10**
"""

import pytest

from nec2_mcp_server.renderers.plotly_renderer import PlotlyRenderer
from nec2_mcp_server.renderers.watermark import WatermarkConfig


# =============================================================================
# Fixed test data (avoids expensive Plotly rendering per hypothesis example)
# =============================================================================

_THETA_DEG = [0.0, 60.0, 120.0, 180.0]
_PHI_DEG = [0.0, 90.0, 180.0, 270.0]
_GAIN_GRID = [
    [5.0, 3.0, 2.0, 3.0],
    [7.0, 6.0, 5.0, 6.0],
    [7.0, 6.0, 5.0, 6.0],
    [5.0, 3.0, 2.0, 3.0],
]


# =============================================================================
# Property Tests
# =============================================================================


def test_3d_watermark_text_present_as_fixed_overlay():
    """Property: When watermark text is configured, 3D HTML output contains the
    watermark text in a fixed-position div.

    **Validates: Requirements 8.10**
    """
    watermark = WatermarkConfig(text="TestWatermark")

    renderer = PlotlyRenderer()
    result = renderer.render_3d_surface(
        theta_deg=_THETA_DEG,
        phi_deg=_PHI_DEG,
        gain_dbi_grid=_GAIN_GRID,
        watermark=watermark,
    )

    assert "TestWatermark" in result.html_content, (
        "Watermark text 'TestWatermark' not found in 3D HTML output"
    )
    assert "position: fixed" in result.html_content, (
        "Watermark should be rendered in a fixed-position div"
    )


def test_3d_no_watermark_overlay_when_none():
    """Property: When watermark is None, no fixed-position overlay exists.

    **Validates: Requirements 8.10**
    """
    renderer = PlotlyRenderer()
    result = renderer.render_3d_surface(
        theta_deg=_THETA_DEG,
        phi_deg=_PHI_DEG,
        gain_dbi_grid=_GAIN_GRID,
        watermark=None,
    )

    assert "position: fixed" not in result.html_content, (
        "No fixed-position overlay should exist when watermark is None"
    )


def test_3d_image_watermark_as_fixed_overlay():
    """Property: When image watermark is configured, 3D HTML contains a
    fixed-position div with an img tag.

    **Validates: Requirements 8.10**
    """
    watermark = WatermarkConfig(image_base64="iVBORw0KGgo=")

    renderer = PlotlyRenderer()
    result = renderer.render_3d_surface(
        theta_deg=_THETA_DEG,
        phi_deg=_PHI_DEG,
        gain_dbi_grid=_GAIN_GRID,
        watermark=watermark,
    )

    assert "position: fixed" in result.html_content, (
        "Image watermark should be in a fixed-position div"
    )
    assert "<img" in result.html_content.lower(), (
        "Image watermark should contain an img tag"
    )
