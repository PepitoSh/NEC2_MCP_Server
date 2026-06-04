# Feature: analysis-visualization, Property 12: 2D Plot Dimensions Bounded
"""Property-based test: For any valid renderer call, the returned PlotResult2D
always has width_px and height_px each between 200 and 4096 inclusive.

**Validates: Requirements 5.2**
"""

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.protocol import PlotResult2D


# =============================================================================
# Hypothesis Strategies
# =============================================================================

formats = st.sampled_from(["svg", "png"])


@st.composite
def swr_plot_inputs(draw):
    """Generate valid inputs for render_swr_plot."""
    n_points = draw(st.integers(min_value=2, max_value=20))
    frequencies = sorted(
        draw(
            st.lists(
                st.floats(min_value=1.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
                min_size=n_points,
                max_size=n_points,
                unique=True,
            )
        )
    )
    swr_values = draw(
        st.lists(
            st.floats(min_value=1.0, max_value=50.0, allow_nan=False, allow_infinity=False),
            min_size=n_points,
            max_size=n_points,
        )
    )
    # Pick min SWR frequency from existing frequencies
    min_swr_freq = draw(st.sampled_from(frequencies))
    # Optionally include bandwidth edges
    has_edges = draw(st.booleans())
    bandwidth_edges = None
    if has_edges and len(frequencies) >= 2:
        low = draw(st.sampled_from(frequencies[: len(frequencies) // 2]))
        high = draw(st.sampled_from(frequencies[len(frequencies) // 2 :]))
        if low < high:
            bandwidth_edges = (low, high)
    fmt = draw(formats)
    return {
        "frequencies_mhz": frequencies,
        "swr_values": swr_values,
        "min_swr_freq": min_swr_freq,
        "bandwidth_edges": bandwidth_edges,
        "format": fmt,
        "watermark": None,
    }


@st.composite
def smith_chart_inputs(draw):
    """Generate valid inputs for render_smith_chart."""
    n_points = draw(st.integers(min_value=2, max_value=20))
    frequencies = sorted(
        draw(
            st.lists(
                st.floats(min_value=1.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
                min_size=n_points,
                max_size=n_points,
                unique=True,
            )
        )
    )
    resistances = draw(
        st.lists(
            st.floats(min_value=0.1, max_value=500.0, allow_nan=False, allow_infinity=False),
            min_size=n_points,
            max_size=n_points,
        )
    )
    reactances = draw(
        st.lists(
            st.floats(min_value=-500.0, max_value=500.0, allow_nan=False, allow_infinity=False),
            min_size=n_points,
            max_size=n_points,
        )
    )
    ref_z = draw(st.floats(min_value=25.0, max_value=100.0, allow_nan=False, allow_infinity=False))
    fmt = draw(formats)
    return {
        "frequencies_mhz": frequencies,
        "resistances": resistances,
        "reactances": reactances,
        "reference_impedance": ref_z,
        "format": fmt,
        "watermark": None,
    }


@st.composite
def impedance_plot_inputs(draw):
    """Generate valid inputs for render_impedance_plot."""
    n_points = draw(st.integers(min_value=2, max_value=20))
    frequencies = sorted(
        draw(
            st.lists(
                st.floats(min_value=1.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
                min_size=n_points,
                max_size=n_points,
                unique=True,
            )
        )
    )
    resistances = draw(
        st.lists(
            st.floats(min_value=0.1, max_value=500.0, allow_nan=False, allow_infinity=False),
            min_size=n_points,
            max_size=n_points,
        )
    )
    reactances = draw(
        st.lists(
            st.floats(min_value=-500.0, max_value=500.0, allow_nan=False, allow_infinity=False),
            min_size=n_points,
            max_size=n_points,
        )
    )
    fmt = draw(formats)
    return {
        "frequencies_mhz": frequencies,
        "resistances": resistances,
        "reactances": reactances,
        "format": fmt,
        "watermark": None,
    }


@st.composite
def polar_pattern_inputs(draw):
    """Generate valid inputs for render_polar_pattern."""
    n_points = draw(st.integers(min_value=4, max_value=36))
    step = 360.0 / n_points
    angles = [i * step for i in range(n_points)]
    gains = draw(
        st.lists(
            st.floats(min_value=-30.0, max_value=20.0, allow_nan=False, allow_infinity=False),
            min_size=n_points,
            max_size=n_points,
        )
    )
    plane_label = draw(st.sampled_from(["E-plane", "H-plane"]))
    # Optionally include a second trace
    has_second = draw(st.booleans())
    second_trace = None
    if has_second:
        second_gains = draw(
            st.lists(
                st.floats(min_value=-30.0, max_value=20.0, allow_nan=False, allow_infinity=False),
                min_size=n_points,
                max_size=n_points,
            )
        )
        second_trace = (angles, second_gains, "H-plane" if plane_label == "E-plane" else "E-plane")
    fmt = draw(formats)
    return {
        "angles_deg": angles,
        "gains_dbi": gains,
        "plane_label": plane_label,
        "second_trace": second_trace,
        "format": fmt,
        "watermark": None,
    }


@st.composite
def rectangular_pattern_inputs(draw):
    """Generate valid inputs for render_rectangular_pattern."""
    n_points = draw(st.integers(min_value=4, max_value=36))
    step = 360.0 / n_points
    angles = [i * step for i in range(n_points)]
    gains = draw(
        st.lists(
            st.floats(min_value=-30.0, max_value=20.0, allow_nan=False, allow_infinity=False),
            min_size=n_points,
            max_size=n_points,
        )
    )
    plane_label = draw(st.sampled_from(["E-plane", "H-plane"]))
    has_second = draw(st.booleans())
    second_trace = None
    if has_second:
        second_gains = draw(
            st.lists(
                st.floats(min_value=-30.0, max_value=20.0, allow_nan=False, allow_infinity=False),
                min_size=n_points,
                max_size=n_points,
            )
        )
        second_trace = (angles, second_gains, "H-plane" if plane_label == "E-plane" else "E-plane")
    fmt = draw(formats)
    return {
        "angles_deg": angles,
        "gains_dbi": gains,
        "plane_label": plane_label,
        "second_trace": second_trace,
        "format": fmt,
        "watermark": None,
    }


# =============================================================================
# Property Test
# =============================================================================


@settings(max_examples=20, deadline=None)
@given(data=st.data())
def test_2d_plot_dimensions_bounded(data):
    """Property 12: For any valid 2D renderer call, width_px and height_px
    are each between 200 and 4096 inclusive.

    **Validates: Requirements 5.2**
    """
    renderer = MatplotlibRenderer()

    # Pick a random 2D renderer method
    method_choice = data.draw(
        st.sampled_from(["swr", "smith", "impedance", "polar", "rectangular"])
    )

    if method_choice == "swr":
        inputs = data.draw(swr_plot_inputs())
        result = renderer.render_swr_plot(**inputs)
    elif method_choice == "smith":
        inputs = data.draw(smith_chart_inputs())
        result = renderer.render_smith_chart(**inputs)
    elif method_choice == "impedance":
        inputs = data.draw(impedance_plot_inputs())
        result = renderer.render_impedance_plot(**inputs)
    elif method_choice == "polar":
        inputs = data.draw(polar_pattern_inputs())
        result = renderer.render_polar_pattern(**inputs)
    else:  # rectangular
        inputs = data.draw(rectangular_pattern_inputs())
        result = renderer.render_rectangular_pattern(**inputs)

    # Verify result is a PlotResult2D
    assert isinstance(result, PlotResult2D), (
        f"Expected PlotResult2D, got {type(result)}"
    )

    # Property 12: dimensions are bounded between 200 and 4096
    assert 200 <= result.width_px <= 4096, (
        f"width_px={result.width_px} is out of bounds [200, 4096] "
        f"for method={method_choice}"
    )
    assert 200 <= result.height_px <= 4096, (
        f"height_px={result.height_px} is out of bounds [200, 4096] "
        f"for method={method_choice}"
    )
