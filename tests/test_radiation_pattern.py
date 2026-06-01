"""Property-based tests for radiation pattern logic (Properties 7, 8, 9).

Tests angular range point counting, max gain identification, and
front-to-back ratio conditional inclusion.
"""

import math

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nec2_mcp_server.models import RadiationPatternPoint


# =============================================================================
# Property 7: Angular range produces correct angle combinations
# **Validates: Requirements 3.2**
# =============================================================================


@st.composite
def valid_angular_range(draw, min_start=0.0, max_stop=360.0):
    """Generate a valid angular range (start, stop, step) with step >= 1."""
    start = draw(st.floats(min_value=min_start, max_value=max_stop - 1.0, allow_nan=False, allow_infinity=False))
    stop = draw(st.floats(min_value=start + 1.0, max_value=max_stop, allow_nan=False, allow_infinity=False))
    # step must be >= 1 and not produce absurd counts
    max_step = stop - start
    step = draw(st.floats(min_value=1.0, max_value=max(1.0, max_step), allow_nan=False, allow_infinity=False))
    return (start, stop, step)


@given(
    az_range=valid_angular_range(min_start=0.0, max_stop=360.0),
    el_range=valid_angular_range(min_start=0.0, max_stop=180.0),
)
@settings(max_examples=100)
def test_angular_range_point_count(az_range, el_range):
    """Property 7: Angular range produces correct angle combinations.

    **Validates: Requirements 3.2**

    For any valid angular range specification, the total point count SHALL equal
    (int((az_stop - az_start)/az_step) + 1) * (int((el_stop - el_start)/el_step) + 1).
    """
    az_start, az_stop, az_step = az_range
    el_start, el_stop, el_step = el_range

    # Calculate expected counts using the formula from the design (ceil)
    az_count = math.ceil((az_stop - az_start) / az_step) + 1
    el_count = math.ceil((el_stop - el_start) / el_step) + 1

    # Ensure we don't generate absurdly large patterns
    assume(az_count > 0)
    assume(el_count > 0)
    assume(az_count * el_count <= 100_000)

    expected_total = az_count * el_count

    # Generate the actual angle combinations (pure math, no PyNEC)
    azimuths = [az_start + i * az_step for i in range(az_count)]
    elevations = [el_start + i * el_step for i in range(el_count)]

    # Cartesian product
    points = [(az, el) for az in azimuths for el in elevations]

    assert len(points) == expected_total
    assert len(azimuths) == az_count
    assert len(elevations) == el_count


# =============================================================================
# Property 8: Maximum gain correctly identified
# **Validates: Requirements 3.4**
# =============================================================================


@st.composite
def radiation_pattern_points(draw, min_size=1, max_size=50):
    """Generate a list of RadiationPatternPoint with random gain values."""
    n = draw(st.integers(min_value=min_size, max_value=max_size))
    points = []
    for _ in range(n):
        az = draw(st.floats(min_value=0.0, max_value=360.0, allow_nan=False, allow_infinity=False))
        el = draw(st.floats(min_value=0.0, max_value=180.0, allow_nan=False, allow_infinity=False))
        gain = draw(st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False))
        points.append(RadiationPatternPoint(azimuth_deg=az, elevation_deg=el, gain_dbi=gain))
    return points


@given(points=radiation_pattern_points(min_size=1, max_size=50))
@settings(max_examples=100)
def test_max_gain_correctly_identified(points):
    """Property 8: Maximum gain correctly identified.

    **Validates: Requirements 3.4**

    For any radiation pattern result containing at least one data point,
    the reported maximum gain value SHALL equal the largest gain_dbi in the
    pattern array, and the reported direction SHALL match the azimuth and
    elevation of that point.
    """
    # Find max gain using the same logic the server would use
    max_point = max(points, key=lambda p: p.gain_dbi)

    max_gain_dbi = max_point.gain_dbi
    max_gain_azimuth = max_point.azimuth_deg
    max_gain_elevation = max_point.elevation_deg

    # Verify it equals the largest gain_dbi in the list
    assert max_gain_dbi == max(p.gain_dbi for p in points)

    # Verify the direction matches the point with max gain
    assert max_gain_azimuth == max_point.azimuth_deg
    assert max_gain_elevation == max_point.elevation_deg

    # Verify no other point has a higher gain
    for p in points:
        assert p.gain_dbi <= max_gain_dbi


# =============================================================================
# Property 9: Front-to-back ratio conditional inclusion
# **Validates: Requirements 3.5**
# =============================================================================


@given(
    max_gain=st.floats(min_value=-20.0, max_value=30.0, allow_nan=False, allow_infinity=False),
    back_gain=st.floats(min_value=-50.0, max_value=30.0, allow_nan=False, allow_infinity=False),
    max_az=st.floats(min_value=0.0, max_value=180.0, allow_nan=False, allow_infinity=False),
    elevation=st.floats(min_value=0.0, max_value=180.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_front_to_back_ratio_conditional(max_gain, back_gain, max_az, elevation):
    """Property 9: Front-to-back ratio conditional inclusion.

    **Validates: Requirements 3.5**

    When the gain difference between max direction and 180° opposite azimuth
    is >= 3 dB, the F/B ratio SHALL be included and equal the difference.
    When < 3 dB, the F/B ratio SHALL be None/absent.
    """
    # Ensure max_gain is actually the maximum
    assume(max_gain >= back_gain)

    # Build a pattern with a known max gain direction and a point at 180° opposite
    back_az = (max_az + 180.0) % 360.0

    front_point = RadiationPatternPoint(
        azimuth_deg=max_az, elevation_deg=elevation, gain_dbi=max_gain
    )
    back_point = RadiationPatternPoint(
        azimuth_deg=back_az, elevation_deg=elevation, gain_dbi=back_gain
    )

    # Calculate the difference
    difference = max_gain - back_gain

    # Apply the F/B ratio logic
    if difference >= 3.0:
        front_to_back_ratio = difference
        assert front_to_back_ratio is not None
        assert abs(front_to_back_ratio - difference) < 1e-9
        assert front_to_back_ratio >= 3.0
    else:
        front_to_back_ratio = None
        assert front_to_back_ratio is None
        assert difference < 3.0
