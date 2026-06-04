# Feature: analysis-visualization, Property 9: Minimum Pattern Points for 3D
"""Property-based test: If theta has < 4 unique values OR phi has < 4 unique values,
the 3D plot handler returns an error. If both have >= 4, it succeeds.

**Validates: Requirements 4.11**
"""

import hypothesis.strategies as st
from hypothesis import given, settings, assume, HealthCheck

from nec2_mcp_server.models import RadiationPatternData, RadiationPatternPoint
from nec2_mcp_server.tools import _render_3d_pattern


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def pattern_data_with_grid(draw, min_theta=1, max_theta=10, min_phi=1, max_phi=10):
    """Generate RadiationPatternData with specified grid dimensions.

    Creates a complete rectangular grid of pattern points.
    """
    n_theta = draw(st.integers(min_value=min_theta, max_value=max_theta))
    n_phi = draw(st.integers(min_value=min_phi, max_value=max_phi))

    # Generate sorted unique theta values (elevation 0-180)
    theta_values = sorted(set(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=180.0, allow_nan=False, allow_infinity=False),
                min_size=n_theta,
                max_size=n_theta * 2,
            )
        )
    ))[:n_theta]

    # Ensure we have exactly n_theta unique values
    if len(theta_values) < n_theta:
        # Pad with evenly spaced values
        step = 180.0 / (n_theta + 1)
        theta_values = [step * (i + 1) for i in range(n_theta)]

    # Generate sorted unique phi values (azimuth 0-360)
    phi_values = sorted(set(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=360.0, allow_nan=False, allow_infinity=False),
                min_size=n_phi,
                max_size=n_phi * 2,
            )
        )
    ))[:n_phi]

    # Ensure we have exactly n_phi unique values
    if len(phi_values) < n_phi:
        step = 360.0 / (n_phi + 1)
        phi_values = [step * (i + 1) for i in range(n_phi)]

    # Build complete grid of pattern points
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

    return RadiationPatternData(
        points=points,
        max_gain_dbi=max_gain,
        max_gain_azimuth_deg=max_gain_az,
        max_gain_elevation_deg=max_gain_el,
    ), n_theta, n_phi


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(data=pattern_data_with_grid(min_theta=1, max_theta=3, min_phi=1, max_phi=3))
def test_insufficient_theta_or_phi_returns_error(data):
    """Property: If theta has < 4 unique values OR phi has < 4 unique values,
    the handler returns an error.

    **Validates: Requirements 4.11**
    """
    pattern_data, n_theta, n_phi = data
    assume(n_theta < 4 or n_phi < 4)

    result = _render_3d_pattern(pattern_data)
    assert result["success"] is False, (
        f"Expected error for {n_theta} theta × {n_phi} phi grid, "
        f"but got success"
    )
    assert "Insufficient pattern data" in result["error"] or "at least 4" in result["error"], (
        f"Error message should mention insufficient data, got: {result['error']}"
    )


@settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(data=pattern_data_with_grid(min_theta=4, max_theta=8, min_phi=4, max_phi=8))
def test_sufficient_theta_and_phi_succeeds(data):
    """Property: If both theta and phi have >= 4 unique values, it succeeds.

    **Validates: Requirements 4.11**
    """
    pattern_data, n_theta, n_phi = data
    assume(n_theta >= 4 and n_phi >= 4)

    result = _render_3d_pattern(pattern_data)
    assert result["success"] is True, (
        f"Expected success for {n_theta} theta × {n_phi} phi grid, "
        f"but got error: {result.get('error', 'unknown')}"
    )
