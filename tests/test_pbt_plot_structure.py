# Feature: analysis-visualization, Property 4: 2D Plot Response Structure
"""Property-based test: 2D plot rendering always produces valid PlotResult2D.

For any valid renderer inputs (frequencies, gains, angles, etc.), a 2D plot
render always returns a PlotResult2D with:
1. `image_bytes` is non-empty bytes
2. `mime_type` is either "image/svg+xml" or "image/png" matching the requested format
3. `width_px` is a positive integer in [200, 4096]
4. `height_px` is a positive integer in [200, 4096]
5. For SVG format: image_bytes contains b"<svg" somewhere
6. For PNG format: image_bytes starts with PNG magic bytes b"\\x89PNG\\r\\n\\x1a\\n"

**Validates: Requirements 2.5, 3.8, 7.9**
"""

import hypothesis.strategies as st
from hypothesis import given, settings, HealthCheck

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.protocol import PlotResult2D


# =============================================================================
# Strategies
# =============================================================================

# Output format: either svg or png
format_strategy = st.sampled_from(["svg", "png"])

# Frequencies: sorted lists of 2-20 positive floats
frequencies_strategy = st.lists(
    st.floats(min_value=1.0, max_value=3000.0, allow_nan=False, allow_infinity=False),
    min_size=2,
    max_size=20,
).map(sorted)

# SWR values: lists of floats >= 1.0
swr_values_strategy = st.lists(
    st.floats(min_value=1.0, max_value=100.0, allow_nan=False, allow_infinity=False),
    min_size=2,
    max_size=20,
)

# Resistances: lists of floats (can be negative for unusual antennas)
resistances_strategy = st.lists(
    st.floats(min_value=-500.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    min_size=2,
    max_size=20,
)

# Reactances: lists of floats
reactances_strategy = st.lists(
    st.floats(min_value=-500.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    min_size=2,
    max_size=20,
)

# Angles: sorted lists of floats 0-360
angles_strategy = st.lists(
    st.floats(min_value=0.0, max_value=360.0, allow_nan=False, allow_infinity=False),
    min_size=2,
    max_size=20,
).map(sorted)

# Gains: lists of floats -40 to 20
gains_strategy = st.lists(
    st.floats(min_value=-40.0, max_value=20.0, allow_nan=False, allow_infinity=False),
    min_size=2,
    max_size=20,
)


# =============================================================================
# Helpers
# =============================================================================

def _assert_plot_result_2d_valid(result: PlotResult2D, requested_format: str) -> None:
    """Assert all structural properties hold for a PlotResult2D."""
    # 1. image_bytes is non-empty bytes
    assert isinstance(result.image_bytes, bytes)
    assert len(result.image_bytes) > 0

    # 2. mime_type matches the requested format
    if requested_format == "svg":
        assert result.mime_type == "image/svg+xml"
    else:
        assert result.mime_type == "image/png"

    # 3. width_px is a positive integer in [200, 4096]
    assert isinstance(result.width_px, int)
    assert 200 <= result.width_px <= 4096

    # 4. height_px is a positive integer in [200, 4096]
    assert isinstance(result.height_px, int)
    assert 200 <= result.height_px <= 4096

    # 5/6. Format-specific content validation
    if requested_format == "svg":
        assert b"<svg" in result.image_bytes
    else:
        assert result.image_bytes[:8] == b"\x89PNG\r\n\x1a\n"


# =============================================================================
# Property tests
# =============================================================================

class TestSwrPlotResponseStructure:
    """SWR plot always returns a valid PlotResult2D."""

    @given(
        frequencies=frequencies_strategy,
        swr_values=swr_values_strategy,
        fmt=format_strategy,
    )
    @settings(max_examples=20, deadline=None)
    def test_swr_plot_structure(self, frequencies, swr_values, fmt):
        """render_swr_plot returns valid PlotResult2D for any valid inputs."""
        # Ensure lengths match
        n = min(len(frequencies), len(swr_values))
        if n < 2:
            return  # Need at least 2 points
        frequencies = frequencies[:n]
        swr_values = swr_values[:n]

        renderer = MatplotlibRenderer()
        result = renderer.render_swr_plot(
            frequencies_mhz=frequencies,
            swr_values=swr_values,
            min_swr_freq=frequencies[0],
            bandwidth_edges=None,
            format=fmt,
        )

        _assert_plot_result_2d_valid(result, fmt)


class TestSmithChartResponseStructure:
    """Smith chart always returns a valid PlotResult2D."""

    @given(
        frequencies=frequencies_strategy,
        resistances=resistances_strategy,
        reactances=reactances_strategy,
        fmt=format_strategy,
    )
    @settings(max_examples=20, deadline=None)
    def test_smith_chart_structure(self, frequencies, resistances, reactances, fmt):
        """render_smith_chart returns valid PlotResult2D for any valid inputs."""
        # Ensure all lists have same length
        n = min(len(frequencies), len(resistances), len(reactances))
        if n < 2:
            return
        frequencies = frequencies[:n]
        resistances = resistances[:n]
        reactances = reactances[:n]

        renderer = MatplotlibRenderer()
        result = renderer.render_smith_chart(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            reference_impedance=50.0,
            format=fmt,
        )

        _assert_plot_result_2d_valid(result, fmt)


class TestImpedancePlotResponseStructure:
    """Impedance plot always returns a valid PlotResult2D."""

    @given(
        frequencies=frequencies_strategy,
        resistances=resistances_strategy,
        reactances=reactances_strategy,
        fmt=format_strategy,
    )
    @settings(max_examples=20, deadline=None)
    def test_impedance_plot_structure(self, frequencies, resistances, reactances, fmt):
        """render_impedance_plot returns valid PlotResult2D for any valid inputs."""
        n = min(len(frequencies), len(resistances), len(reactances))
        if n < 2:
            return
        frequencies = frequencies[:n]
        resistances = resistances[:n]
        reactances = reactances[:n]

        renderer = MatplotlibRenderer()
        result = renderer.render_impedance_plot(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            format=fmt,
        )

        _assert_plot_result_2d_valid(result, fmt)


class TestPolarPatternResponseStructure:
    """Polar pattern plot always returns a valid PlotResult2D."""

    @given(
        angles=angles_strategy,
        gains=gains_strategy,
        fmt=format_strategy,
    )
    @settings(max_examples=20, deadline=None)
    def test_polar_pattern_structure(self, angles, gains, fmt):
        """render_polar_pattern returns valid PlotResult2D for any valid inputs."""
        n = min(len(angles), len(gains))
        if n < 2:
            return
        angles = angles[:n]
        gains = gains[:n]

        renderer = MatplotlibRenderer()
        result = renderer.render_polar_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format=fmt,
        )

        _assert_plot_result_2d_valid(result, fmt)


class TestRectangularPatternResponseStructure:
    """Rectangular pattern plot always returns a valid PlotResult2D."""

    @given(
        angles=angles_strategy,
        gains=gains_strategy,
        fmt=format_strategy,
    )
    @settings(max_examples=20, deadline=None)
    def test_rectangular_pattern_structure(self, angles, gains, fmt):
        """render_rectangular_pattern returns valid PlotResult2D for any valid inputs."""
        n = min(len(angles), len(gains))
        if n < 2:
            return
        angles = angles[:n]
        gains = gains[:n]

        renderer = MatplotlibRenderer()
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format=fmt,
        )

        _assert_plot_result_2d_valid(result, fmt)
