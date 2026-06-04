# Feature: analysis-visualization, Property 1: Beamwidth Computation Correctness
"""Property-based test: For any radiation pattern with an identifiable main lobe,
the computed beamwidth is always positive and less than 360°. The beamwidth is
invariant under angular rotation (shifting all angles by a constant offset) and
invariant under uniform gain scaling (adding a constant to all gains).

**Validates: Requirements 1.1, 1.7**
"""

import math

import hypothesis.strategies as st
import pytest
from hypothesis import given, settings, assume

from nec2_mcp_server.beamwidth import compute_beamwidth


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def gaussian_radiation_pattern(draw):
    """Generate a radiation pattern with a clear Gaussian-shaped main lobe.

    Produces:
    - angles: sorted list of floats from 0 to 360 with at least 10 points
    - gains: Gaussian-shaped pattern with random peak position and width
    - threshold_db: float between 1.0 and 20.0

    The pattern is constructed as:
        gain(angle) = peak_gain - floor_offset + amplitude * exp(-(d^2) / (2 * sigma^2))

    where d is the angular distance from peak_center, accounting for wrapping.
    """
    # Number of points: at least 10, up to 72 (5-degree spacing equivalent)
    num_points = draw(st.integers(min_value=10, max_value=72))

    # Generate evenly-spaced angles from 0 to just below 360
    # (full circular pattern for wrapping support)
    step = 360.0 / num_points
    angles = [i * step for i in range(num_points)]

    # Gaussian parameters
    peak_center = draw(st.floats(min_value=0.0, max_value=359.9))
    # Sigma controls the width of the main lobe (in degrees)
    # Keep sigma large enough relative to angular step so we get clear crossings
    sigma = draw(st.floats(min_value=step * 2.0, max_value=80.0))

    # Peak gain and floor
    peak_gain = draw(st.floats(min_value=-10.0, max_value=20.0))
    # Amplitude must be large enough to ensure threshold crossings exist
    # We need amplitude > threshold_db for the pattern to cross the threshold
    threshold_db = draw(st.floats(min_value=1.0, max_value=20.0))
    # Ensure the dynamic range exceeds the threshold
    amplitude = draw(
        st.floats(min_value=threshold_db + 5.0, max_value=threshold_db + 40.0)
    )

    # Build the gain pattern
    gains = []
    for angle in angles:
        # Angular distance from peak, accounting for wrapping
        d = abs(angle - peak_center)
        if d > 180.0:
            d = 360.0 - d
        gain = peak_gain - amplitude + amplitude * math.exp(-(d ** 2) / (2 * sigma ** 2))
        gains.append(gain)

    return angles, gains, threshold_db


@st.composite
def gain_scale_factor(draw):
    """Generate a gain scale factor (offset in dB to add to all gains)."""
    return draw(st.floats(min_value=-50.0, max_value=50.0))


@st.composite
def angle_offset(draw):
    """Generate an angular offset for rotation (0 to 360 exclusive)."""
    return draw(st.floats(min_value=0.1, max_value=359.9))


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(pattern=gaussian_radiation_pattern())
def test_beamwidth_positive_and_bounded(pattern):
    """Property: For any pattern with a clear main lobe, the computed beamwidth
    is always positive and less than 360 degrees.

    **Validates: Requirements 1.1, 1.7**
    """
    angles, gains, threshold_db = pattern

    try:
        result = compute_beamwidth(angles, gains, threshold_db)
    except ValueError:
        # If ValueError is raised, it means no identifiable main lobe
        # or insufficient data — this is acceptable behavior per the spec.
        return

    assert result.beamwidth_deg > 0.0, (
        f"Beamwidth must be positive, got {result.beamwidth_deg}"
    )
    assert result.beamwidth_deg < 360.0, (
        f"Beamwidth must be less than 360°, got {result.beamwidth_deg}"
    )


@settings(max_examples=50)
@given(pattern=gaussian_radiation_pattern(), offset=gain_scale_factor())
def test_beamwidth_invariant_under_gain_scaling(pattern, offset):
    """Property: Scaling all gain values by a constant (adding a constant in dB)
    doesn't change the beamwidth, because only relative differences matter for
    threshold crossing detection.

    **Validates: Requirements 1.1, 1.7**
    """
    angles, gains, threshold_db = pattern

    # Compute beamwidth on original pattern
    try:
        result_original = compute_beamwidth(angles, gains, threshold_db)
    except ValueError:
        # Skip if original pattern has no identifiable lobe
        return

    # Scale all gains by adding a constant offset (uniform shift in dB)
    gains_scaled = [g + offset for g in gains]

    try:
        result_scaled = compute_beamwidth(angles, gains_scaled, threshold_db)
    except ValueError:
        # This should not happen if original succeeded — same relative differences
        pytest.fail(
            f"Original pattern succeeded but scaled pattern raised ValueError. "
            f"Offset: {offset}"
        )

    # Beamwidths should be equal (within floating point tolerance)
    assert abs(result_original.beamwidth_deg - result_scaled.beamwidth_deg) < 1e-6, (
        f"Beamwidth changed after gain scaling: "
        f"original={result_original.beamwidth_deg}, "
        f"scaled={result_scaled.beamwidth_deg}, offset={offset}"
    )


@settings(max_examples=50)
@given(pattern=gaussian_radiation_pattern(), offset=angle_offset())
def test_beamwidth_invariant_under_angular_rotation(pattern, offset):
    """Property: Shifting all angles by a constant offset (wrapping around 360°)
    doesn't change the computed beamwidth. The beam may move but its width
    remains the same.

    **Validates: Requirements 1.1, 1.7**
    """
    angles, gains, threshold_db = pattern

    # Compute beamwidth on original pattern
    try:
        result_original = compute_beamwidth(angles, gains, threshold_db)
    except ValueError:
        # Skip if original pattern has no identifiable lobe
        return

    # Rotate all angles by offset, wrapping around 360
    angles_rotated = [(a + offset) % 360.0 for a in angles]

    # The gains stay paired with their original angles, just the angle values shift.
    # We need to sort by angle to maintain the expected input format.
    paired = sorted(zip(angles_rotated, gains))
    angles_sorted = [a for a, _ in paired]
    gains_sorted = [g for _, g in paired]

    try:
        result_rotated = compute_beamwidth(angles_sorted, gains_sorted, threshold_db)
    except ValueError:
        # Rotation should not invalidate the pattern
        pytest.fail(
            f"Original pattern succeeded but rotated pattern raised ValueError. "
            f"Offset: {offset}"
        )

    # Beamwidths should be equal (within reasonable tolerance due to interpolation
    # at different sample positions after rotation)
    tolerance = 360.0 / len(angles)  # One angular step tolerance
    assert abs(result_original.beamwidth_deg - result_rotated.beamwidth_deg) < tolerance, (
        f"Beamwidth changed after angular rotation: "
        f"original={result_original.beamwidth_deg}, "
        f"rotated={result_rotated.beamwidth_deg}, offset={offset}, "
        f"tolerance={tolerance}"
    )
