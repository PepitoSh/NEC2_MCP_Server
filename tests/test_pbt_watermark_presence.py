# Feature: analysis-visualization, Property 19: Watermark Presence Controlled by Configuration
"""Property-based test: When watermark=None, no watermark text appears in SVG output.
When watermark with text is provided, the text appears.

**Validates: Requirements 8.1, 8.8**
"""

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
    n_points = draw(st.integers(min_value=3, max_value=10))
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
def watermark_text_st(draw):
    """Generate a watermark text string.

    Restricted to ASCII letters and digits to avoid:
    - Missing glyphs in DejaVu Sans (CJK, supplementary plane characters)
    - XML escaping of special characters (&, <, >, ", ') in SVG output
    """
    return draw(
        st.text(
            alphabet=st.characters(
                whitelist_categories=("L", "N"),
                max_codepoint=127,
            ),
            min_size=3,
            max_size=30,
        ).filter(lambda s: len(s.strip()) > 0)
    )


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=10, deadline=None)
@given(data=swr_plot_data())
def test_no_watermark_when_none(data):
    """Property: When watermark=None, SVG output does NOT contain watermark text.

    **Validates: Requirements 8.1, 8.8**
    """
    frequencies, swr_values, min_swr_freq = data

    renderer = MatplotlibRenderer()
    result = renderer.render_swr_plot(
        frequencies_mhz=frequencies,
        swr_values=swr_values,
        min_swr_freq=min_swr_freq,
        bandwidth_edges=None,
        format="svg",
        watermark=None,
    )

    svg_text = result.image_bytes.decode("utf-8")
    # A specific known watermark text should not appear
    assert "BRAND" not in svg_text, (
        "SVG should not contain watermark text when watermark=None"
    )


@settings(max_examples=10, deadline=None)
@given(data=swr_plot_data(), wm_text=watermark_text_st())
def test_watermark_text_present_when_configured(data, wm_text):
    """Property: When watermark=WatermarkConfig(text=X), SVG output DOES contain X.

    **Validates: Requirements 8.1, 8.8**
    """
    frequencies, swr_values, min_swr_freq = data

    watermark = WatermarkConfig(text=wm_text)

    renderer = MatplotlibRenderer()
    result = renderer.render_swr_plot(
        frequencies_mhz=frequencies,
        swr_values=swr_values,
        min_swr_freq=min_swr_freq,
        bandwidth_edges=None,
        format="svg",
        watermark=watermark,
    )

    svg_text = result.image_bytes.decode("utf-8")
    assert wm_text in svg_text, (
        f"SVG should contain watermark text '{wm_text}' when configured"
    )
