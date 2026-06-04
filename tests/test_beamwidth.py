"""Unit tests for the beamwidth computation module."""

import math

import pytest

from nec2_mcp_server.beamwidth import BeamwidthResult, compute_beamwidth


class TestComputeBeamwidthBasic:
    """Tests for basic beamwidth computation correctness."""

    def test_cosine_squared_pattern_3db(self):
        """cos^2 pattern should have ~66.4° 3dB beamwidth."""
        angles = list(range(0, 360, 1))
        gains = [10.0 * math.cos(math.radians(a)) ** 2 for a in angles]
        result = compute_beamwidth(angles, gains, 3.0)

        # Theoretical: 2 * acos(sqrt(0.7)) ≈ 66.42°
        theoretical = 2 * math.degrees(math.acos(math.sqrt(0.7)))
        assert abs(result.beamwidth_deg - theoretical) < 0.1
        assert result.peak_gain_dbi == 10.0
        assert result.peak_angle_deg == 0.0
        assert result.warnings == []

    def test_peak_at_180_degrees(self):
        """Pattern with peak at 180° should work correctly."""
        angles = list(range(0, 360, 5))
        gains = [
            -20.0 + 30.0 * math.exp(-((a - 180) ** 2) / (2 * 30**2))
            for a in angles
        ]
        result = compute_beamwidth(angles, gains, 3.0)

        assert result.peak_angle_deg == 180.0
        assert result.peak_gain_dbi == pytest.approx(10.0, abs=0.1)
        assert 20.0 < result.beamwidth_deg < 40.0

    def test_peak_at_boundary_wrapping(self):
        """Pattern with peak at 0° should correctly wrap around 360°."""
        angles = list(range(0, 360, 5))
        # Gaussian centered at 0 that wraps around 360
        gains = [
            -20.0 + 30.0 * math.exp(-(min(a, 360 - a) ** 2) / (2 * 20**2))
            for a in angles
        ]
        result = compute_beamwidth(angles, gains, 3.0)

        assert result.peak_angle_deg == 0.0
        assert result.peak_gain_dbi == pytest.approx(10.0, abs=0.1)
        # Beamwidth should be symmetric around 0
        assert 10.0 < result.beamwidth_deg < 30.0

    def test_non_circular_elevation_pattern(self):
        """Non-circular pattern (0-180°) should work without wrapping."""
        angles = list(range(0, 181, 5))
        gains = [10.0 * math.cos(math.radians(a - 90)) ** 2 for a in angles]
        result = compute_beamwidth(angles, gains, 3.0)

        assert result.peak_angle_deg == 90.0
        assert result.peak_gain_dbi == pytest.approx(10.0, abs=0.01)
        # Same as cos^2 pattern
        theoretical = 2 * math.degrees(math.acos(math.sqrt(0.7)))
        assert abs(result.beamwidth_deg - theoretical) < 1.0

    def test_different_thresholds(self):
        """Larger threshold should produce wider beamwidth."""
        angles = list(range(0, 360, 1))
        # Use a pattern with sufficient dynamic range (>10 dB)
        gains = [
            -30.0 + 40.0 * math.exp(-(min(a, 360 - a) ** 2) / (2 * 40**2))
            for a in angles
        ]

        result_3db = compute_beamwidth(angles, gains, 3.0)
        result_6db = compute_beamwidth(angles, gains, 6.0)
        result_10db = compute_beamwidth(angles, gains, 10.0)

        assert result_3db.beamwidth_deg < result_6db.beamwidth_deg
        assert result_6db.beamwidth_deg < result_10db.beamwidth_deg


class TestComputeBeamwidthEdgeCases:
    """Tests for edge case handling."""

    def test_uniform_gain_raises_valueerror(self):
        """Uniform gain (no main lobe) should raise ValueError."""
        angles = list(range(0, 360, 5))
        gains = [5.0] * len(angles)

        with pytest.raises(ValueError, match="No identifiable main lobe"):
            compute_beamwidth(angles, gains, 3.0)

    def test_insufficient_resolution_warning(self):
        """When beam is narrower than angular step, return step + warning."""
        angles = list(range(0, 360, 10))
        gains = [-10.0] * len(angles)
        gains[0] = 10.0  # Single peak sample
        gains[1] = -5.0  # Adjacent well below threshold
        gains[-1] = -5.0

        result = compute_beamwidth(angles, gains, 3.0)

        assert result.beamwidth_deg == 10.0  # angular step
        assert len(result.warnings) == 1
        assert "approximately equals angular resolution" in result.warnings[0]

    def test_mismatched_lengths_raises_valueerror(self):
        """Mismatched input lengths should raise ValueError."""
        with pytest.raises(ValueError, match="same length"):
            compute_beamwidth([0, 1, 2], [0, 1], 3.0)

    def test_too_few_points_raises_valueerror(self):
        """Fewer than 3 points should raise ValueError."""
        with pytest.raises(ValueError, match="Insufficient data points"):
            compute_beamwidth([0, 1], [5, 3], 3.0)

    def test_identical_angles_raises_valueerror(self):
        """All identical angles should raise ValueError."""
        with pytest.raises(ValueError, match="identical"):
            compute_beamwidth([5.0, 5.0, 5.0], [10.0, 5.0, 3.0], 3.0)

    def test_threshold_larger_than_dynamic_range(self):
        """If threshold exceeds dynamic range, no crossing found -> ValueError."""
        angles = list(range(0, 360, 5))
        # Only 10 dB of dynamic range
        gains = [10.0 * math.cos(math.radians(a)) ** 2 for a in angles]
        # min gain is 0 dBi (at 90°), peak is 10.0, range = 10 dB
        # Threshold of 20 dB means we need gain at -10 dBi, which doesn't exist

        with pytest.raises(ValueError, match="No identifiable main lobe"):
            compute_beamwidth(angles, gains, 20.0)


class TestBeamwidthResult:
    """Tests for the BeamwidthResult dataclass."""

    def test_default_warnings_empty(self):
        """Default warnings should be an empty list."""
        result = BeamwidthResult(
            beamwidth_deg=45.0,
            peak_gain_dbi=7.5,
            peak_angle_deg=90.0,
        )
        assert result.warnings == []

    def test_warnings_preserved(self):
        """Warnings should be preserved when set."""
        result = BeamwidthResult(
            beamwidth_deg=10.0,
            peak_gain_dbi=7.5,
            peak_angle_deg=0.0,
            warnings=["Resolution warning"],
        )
        assert result.warnings == ["Resolution warning"]
