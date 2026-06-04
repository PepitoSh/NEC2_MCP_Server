# Feature: analysis-visualization, Property 9: Minimum Pattern Points for 3D
"""Property-based test: Verifies that the plot_radiation_pattern tool handler
with plot_type="3d_surface" rejects grids with < 4 unique theta or < 4 unique phi
values, and accepts grids with >= 4 theta × >= 4 phi forming a complete rectangular grid.

**Validates: Requirements 4.11**
"""

import hypothesis.strategies as st
from hypothesis import given, settings, assume

from nec2_mcp_server.models import (
    RadiationPatternData,
    RadiationPatternPoint,
    SimulationResults,
)
from nec2_mcp_server.state import ServerState
from nec2_mcp_server.tools import plot_radiation_pattern, set_state


# =============================================================================
# Hypothesis Strategies
# =============================================================================

FREQ = 146.0


@st.composite
def insufficient_grid_data(draw):
    """Generate RadiationPatternData with < 4 unique theta OR < 4 unique phi values.

    This always produces grids that should be rejected by the 3D handler.
    """
    # Choose whether theta or phi (or both) is insufficient
    choice = draw(st.sampled_from(["theta_short", "phi_short", "both_short"]))

    if choice == "theta_short":
        n_theta = draw(st.integers(min_value=1, max_value=3))
        n_phi = draw(st.integers(min_value=4, max_value=12))
    elif choice == "phi_short":
        n_theta = draw(st.integers(min_value=4, max_value=12))
        n_phi = draw(st.integers(min_value=1, max_value=3))
    else:  # both_short
        n_theta = draw(st.integers(min_value=1, max_value=3))
        n_phi = draw(st.integers(min_value=1, max_value=3))

    # Generate evenly spaced theta and phi values to guarantee uniqueness
    theta_step = 180.0 / (n_theta + 1)
    theta_values = [theta_step * (i + 1) for i in range(n_theta)]

    phi_step = 360.0 / (n_phi + 1)
    phi_values = [phi_step * (i + 1) for i in range(n_phi)]

    # Build complete rectangular grid of pattern points
    points = []
    max_gain = -999.0
    max_gain_az = 0.0
    max_gain_el = 0.0

    for theta in theta_values:
        for phi in phi_values:
            gain = draw(st.floats(min_value=-30.0, max_value=15.0))
            points.append(RadiationPatternPoint(
                azimuth_deg=phi,
                elevation_deg=theta,
                gain_dbi=gain,
            ))
            if gain > max_gain:
                max_gain = gain
                max_gain_az = phi
                max_gain_el = theta

    pattern = RadiationPatternData(
        points=points,
        max_gain_dbi=max_gain,
        max_gain_azimuth_deg=max_gain_az,
        max_gain_elevation_deg=max_gain_el,
    )
    return pattern, n_theta, n_phi


@st.composite
def sufficient_grid_data(draw):
    """Generate RadiationPatternData with >= 4 unique theta AND >= 4 unique phi values.

    This always produces complete rectangular grids that should be accepted.
    """
    n_theta = draw(st.integers(min_value=4, max_value=10))
    n_phi = draw(st.integers(min_value=4, max_value=10))

    # Generate evenly spaced theta and phi values to guarantee uniqueness
    theta_step = 180.0 / (n_theta + 1)
    theta_values = [round(theta_step * (i + 1), 6) for i in range(n_theta)]

    phi_step = 360.0 / (n_phi + 1)
    phi_values = [round(phi_step * (i + 1), 6) for i in range(n_phi)]

    # Build complete rectangular grid of pattern points
    points = []
    max_gain = -999.0
    max_gain_az = 0.0
    max_gain_el = 0.0

    for theta in theta_values:
        for phi in phi_values:
            gain = draw(st.floats(min_value=-30.0, max_value=15.0))
            points.append(RadiationPatternPoint(
                azimuth_deg=phi,
                elevation_deg=theta,
                gain_dbi=gain,
            ))
            if gain > max_gain:
                max_gain = gain
                max_gain_az = phi
                max_gain_el = theta

    pattern = RadiationPatternData(
        points=points,
        max_gain_dbi=max_gain,
        max_gain_azimuth_deg=max_gain_az,
        max_gain_elevation_deg=max_gain_el,
    )
    return pattern, n_theta, n_phi


def _setup_state_with_pattern(pattern_data: RadiationPatternData) -> None:
    """Set up the module-level ServerState with pattern data at FREQ."""
    state = ServerState()
    state.simulation_results = SimulationResults(
        frequencies_mhz=[FREQ],
        impedance_data=[],
        has_radiation_pattern=True,
        radiation_patterns={FREQ: pattern_data},
    )
    set_state(state)


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=30, deadline=None)
@given(data=insufficient_grid_data())
def test_insufficient_grid_rejected_by_tool_handler(data):
    """Property: Any grid with < 4 unique theta or < 4 unique phi values should
    be rejected by plot_radiation_pattern with plot_type="3d_surface".

    **Validates: Requirements 4.11**
    """
    pattern_data, n_theta, n_phi = data
    assume(n_theta < 4 or n_phi < 4)

    _setup_state_with_pattern(pattern_data)

    result = plot_radiation_pattern(plot_type="3d_surface", frequency_mhz=FREQ)

    assert result["success"] is False, (
        f"Expected error for {n_theta} theta × {n_phi} phi grid, "
        f"but got success"
    )
    # Error message should mention insufficient data or minimum requirements
    error_msg = result["error"].lower()
    assert "at least 4" in error_msg or "insufficient" in error_msg, (
        f"Error message should mention minimum point requirements, "
        f"got: {result['error']}"
    )


@settings(max_examples=30, deadline=None)
@given(data=sufficient_grid_data())
def test_sufficient_grid_accepted_by_tool_handler(data):
    """Property: Any grid with >= 4 theta × >= 4 phi values that forms a
    complete rectangular grid should succeed (not be rejected on structural grounds).

    **Validates: Requirements 4.11**
    """
    pattern_data, n_theta, n_phi = data
    assume(n_theta >= 4 and n_phi >= 4)

    _setup_state_with_pattern(pattern_data)

    result = plot_radiation_pattern(plot_type="3d_surface", frequency_mhz=FREQ)

    assert result["success"] is True, (
        f"Expected success for {n_theta} theta × {n_phi} phi grid, "
        f"but got error: {result.get('error', 'unknown')}"
    )
    # Verify 3D response structure
    assert result["data"]["content_type"] == "text/html"
    assert len(result["data"]["content"]) > 0
