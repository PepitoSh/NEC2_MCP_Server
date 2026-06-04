# Feature: analysis-visualization, Property 22: Watermark Image Scaling
"""Property-based test: Image watermark renders without error regardless of
image content. We verify no crash with various base64 inputs.

**Validates: Requirements 8.6**
"""

import base64

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.watermark import WatermarkConfig


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def swr_plot_data(draw):
    """Generate valid SWR plot input data."""
    n_points = draw(st.integers(min_value=3, max_value=8))
    freq_start = draw(st.floats(min_value=1.0, max_value=100.0))
    freq_step = draw(st.floats(min_value=0.5, max_value=5.0))

    frequencies = [freq_start + i * freq_step for i in range(n_points)]
    swr_values = [
        draw(st.floats(min_value=1.0, max_value=10.0))
        for _ in range(n_points)
    ]
    min_swr_idx = swr_values.index(min(swr_values))
    min_swr_freq = frequencies[min_swr_idx]

    return frequencies, swr_values, min_swr_freq


@st.composite
def random_base64_image(draw):
    """Generate a random base64-encoded string simulating image data."""
    # Generate random bytes and encode as base64
    raw_bytes = draw(st.binary(min_size=10, max_size=200))
    return base64.b64encode(raw_bytes).decode("ascii")


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=10, deadline=None)
@given(data=swr_plot_data(), image_b64=random_base64_image())
def test_image_watermark_no_crash(data, image_b64):
    """Property: Image watermark renders without error regardless of image content.

    **Validates: Requirements 8.6**
    """
    frequencies, swr_values, min_swr_freq = data

    watermark = WatermarkConfig(image_base64=image_b64)

    renderer = MatplotlibRenderer()

    # Should not raise any exception
    result = renderer.render_swr_plot(
        frequencies_mhz=frequencies,
        swr_values=swr_values,
        min_swr_freq=min_swr_freq,
        bandwidth_edges=None,
        format="svg",
        watermark=watermark,
    )

    # Basic sanity: result should be valid
    assert result.image_bytes is not None
    assert len(result.image_bytes) > 0
    assert result.mime_type == "image/svg+xml"
