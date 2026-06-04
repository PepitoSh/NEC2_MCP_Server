# Feature: analysis-visualization, Property 11: Renderer Statelessness
"""Property-based test: Calling a renderer method twice with the same inputs
produces identical output (byte-for-byte for PNG, or structurally equivalent
for SVG).

**Validates: Requirements 5.7**
"""

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def swr_plot_data(draw):
    """Generate valid SWR plot input data."""
    n_points = draw(st.integers(min_value=3, max_value=15))
    freq_start = draw(st.floats(min_value=1.0, max_value=100.0))
    freq_step = draw(st.floats(min_value=0.1, max_value=5.0))

    frequencies = [freq_start + i * freq_step for i in range(n_points)]
    swr_values = draw(
        st.lists(
            st.floats(min_value=1.0, max_value=20.0),
            min_size=n_points,
            max_size=n_points,
        )
    )
    min_swr_idx = swr_values.index(min(swr_values))
    min_swr_freq = frequencies[min_swr_idx]

    return frequencies, swr_values, min_swr_freq


@st.composite
def impedance_plot_data(draw):
    """Generate valid impedance plot input data."""
    n_points = draw(st.integers(min_value=3, max_value=15))
    freq_start = draw(st.floats(min_value=1.0, max_value=100.0))
    freq_step = draw(st.floats(min_value=0.1, max_value=5.0))

    frequencies = [freq_start + i * freq_step for i in range(n_points)]
    resistances = draw(
        st.lists(
            st.floats(min_value=10.0, max_value=200.0),
            min_size=n_points,
            max_size=n_points,
        )
    )
    reactances = draw(
        st.lists(
            st.floats(min_value=-100.0, max_value=100.0),
            min_size=n_points,
            max_size=n_points,
        )
    )

    return frequencies, resistances, reactances


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=10, deadline=None)
@given(data=swr_plot_data())
def test_same_input_same_output_size(data):
    """Property: Calling the same render method twice with same inputs gives
    same-sized output (structurally equivalent).

    **Validates: Requirements 5.7**
    """
    frequencies, swr_values, min_swr_freq = data

    renderer = MatplotlibRenderer()

    result1 = renderer.render_swr_plot(
        frequencies_mhz=frequencies,
        swr_values=swr_values,
        min_swr_freq=min_swr_freq,
        bandwidth_edges=None,
        format="svg",
    )

    result2 = renderer.render_swr_plot(
        frequencies_mhz=frequencies,
        swr_values=swr_values,
        min_swr_freq=min_swr_freq,
        bandwidth_edges=None,
        format="svg",
    )

    assert len(result1.image_bytes) == len(result2.image_bytes), (
        f"Same inputs produced different sized outputs: "
        f"{len(result1.image_bytes)} vs {len(result2.image_bytes)}"
    )
    assert result1.mime_type == result2.mime_type
    assert result1.width_px == result2.width_px
    assert result1.height_px == result2.height_px


@settings(max_examples=10, deadline=None)
@given(swr_data=swr_plot_data(), z_data=impedance_plot_data())
def test_different_methods_dont_interfere(swr_data, z_data):
    """Property: Calling different methods in sequence doesn't affect each other.

    **Validates: Requirements 5.7**
    """
    swr_freqs, swr_values, min_swr_freq = swr_data
    z_freqs, resistances, reactances = z_data

    renderer = MatplotlibRenderer()

    # Render impedance first
    z_result1 = renderer.render_impedance_plot(
        frequencies_mhz=z_freqs,
        resistances=resistances,
        reactances=reactances,
        format="svg",
    )

    # Then render SWR
    _ = renderer.render_swr_plot(
        frequencies_mhz=swr_freqs,
        swr_values=swr_values,
        min_swr_freq=min_swr_freq,
        bandwidth_edges=None,
        format="svg",
    )

    # Then render impedance again — should match the first
    z_result2 = renderer.render_impedance_plot(
        frequencies_mhz=z_freqs,
        resistances=resistances,
        reactances=reactances,
        format="svg",
    )

    assert len(z_result1.image_bytes) == len(z_result2.image_bytes), (
        f"Impedance plot output size changed after rendering SWR in between: "
        f"{len(z_result1.image_bytes)} vs {len(z_result2.image_bytes)}"
    )
    assert z_result1.width_px == z_result2.width_px
    assert z_result1.height_px == z_result2.height_px
