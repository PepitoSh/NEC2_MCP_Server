# Feature: analysis-visualization, Property 9: Minimum Pattern Points for 3D
"""Property-based test: The plot_radiation_pattern tool returns an error when
given fewer than 4 unique theta or phi values for 3d_surface plot type.

**Validates: Requirements 4.11**
"""

import hypothesis.strategies as st
from hypothesis import given, settings, assume

from nec2_mcp_server.models import RadiationPatternData, RadiationPatternPoint
from nec2_mcp_server.tools import _render_3d_pattern


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def insufficient_theta_pattern(draw):
    """Generate pattern data with fewer than 4 unique theta values."""
    n_theta = draw(st.integers(min_value=1, max_value=3))
    n_phi = draw(st.integers(min_value=4, max_value=8))

    theta_values = sorted(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=180.0, allow_nan=False, allow_infinity=False),
                min_size=n_theta,
                max_size=n_theta,
                unique=True,
            )
        )
    )

    phi_values = sorted(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=360.0, allow_nan=False, allow_infinity=False),
                min_size=n_phi,
                max_size=n_phi,
                unique=True,
            )
        )
    )

    points = []
    max_gain = -999.0
    max_gain_az = 0.0
    max_gain_el = 0.0
    for theta in theta_values:
        for phi in phi_values:
            gain = draw(st.floats(min_value=-30.0, max_value=10.0))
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
    )


@st.composite
def insufficient_phi_pattern(draw):
    """Generate pattern data with fewer than 4 unique phi values."""
    n_theta = draw(st.integers(min_value=4, max_value=8))
    n_phi = draw(st.integers(min_value=1, max_value=3))

    theta_values = sorted(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=180.0, allow_nan=False, allow_infinity=False),
                min_size=n_theta,
                max_size=n_theta,
                unique=True,
            )
        )
    )

    phi_values = sorted(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=360.0, allow_nan=False, allow_infinity=False),
                min_size=n_phi,
                max_size=n_phi,
                unique=True,
            )
        )
    )

    points = []
    max_gain = -999.0
    max_gain_az = 0.0
    max_gain_el = 0.0
    for theta in theta_values:
        for phi in phi_values:
            gain = draw(st.floats(min_value=-30.0, max_value=10.0))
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
    )


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(pattern=insufficient_theta_pattern())
def test_insufficient_theta_returns_error(pattern):
    """Property: Fewer than 4 unique theta values → error response.

    **Validates: Requirements 4.11**
    """
    result = _render_3d_pattern(pattern)

    assert result.get("success") is False or "error" in result, (
        f"Expected error for insufficient theta values, got success"
    )


@settings(max_examples=50)
@given(pattern=insufficient_phi_pattern())
def test_insufficient_phi_returns_error(pattern):
    """Property: Fewer than 4 unique phi values → error response.

    **Validates: Requirements 4.11**
    """
    result = _render_3d_pattern(pattern)

    assert result.get("success") is False or "error" in result, (
        f"Expected error for insufficient phi values, got success"
    )
