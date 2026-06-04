"""Beamwidth computation module.

Pure function module for computing antenna beamwidth from radiation
pattern data. No dependencies on state or renderers.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BeamwidthResult:
    """Result of a beamwidth computation for a single plane cut.

    Attributes:
        beamwidth_deg: Angular width between threshold-crossing points (degrees).
        peak_gain_dbi: Maximum gain value in the cut (dBi).
        peak_angle_deg: Angle of maximum gain in the cut (degrees).
        warnings: List of warning messages (e.g., insufficient resolution).
    """

    beamwidth_deg: float
    peak_gain_dbi: float
    peak_angle_deg: float
    warnings: list[str] = field(default_factory=list)


def _interpolate_crossing_offset(
    offset1: float,
    gain1: float,
    offset2: float,
    gain2: float,
    threshold: float,
) -> float:
    """Linearly interpolate between two points (given as angular offsets from peak)
    to find the offset where gain equals the threshold.

    Args:
        offset1: Angular offset from peak for point 1.
        gain1: Gain at point 1.
        offset2: Angular offset from peak for point 2.
        gain2: Gain at point 2.
        threshold: The gain threshold to find.

    Returns:
        Interpolated angular offset where gain equals threshold.
    """
    if gain2 == gain1:
        return (offset1 + offset2) / 2.0
    t = (threshold - gain1) / (gain2 - gain1)
    return offset1 + t * (offset2 - offset1)


def compute_beamwidth(
    angles_deg: list[float],
    gains_dbi: list[float],
    threshold_db: float = 3.0,
) -> BeamwidthResult:
    """Compute beamwidth from a 1D gain cut.

    Algorithm:
    1. Find the peak gain and its angle (peak_angle).
    2. Walk left from peak to find where gain drops below (peak - threshold_db).
    3. Walk right from peak similarly.
    4. Interpolate linearly between adjacent samples at each crossing.
    5. Beamwidth = right_crossing_offset + left_crossing_offset.

    Handles circular wrapping for patterns spanning 0-360 degrees.

    Args:
        angles_deg: List of angle values in degrees (must be same length as gains_dbi,
                    at least 3 points).
        gains_dbi: List of gain values in dBi at corresponding angles.
        threshold_db: Gain drop from peak to define beamwidth edges (default 3.0 dB).

    Returns:
        BeamwidthResult with beamwidth, peak gain, peak angle, and any warnings.

    Raises:
        ValueError: If inputs are invalid or no identifiable main lobe exists.
    """
    if len(angles_deg) != len(gains_dbi):
        raise ValueError("angles_deg and gains_dbi must have the same length")
    if len(angles_deg) < 3:
        raise ValueError("Insufficient data points")

    n = len(angles_deg)

    # Find peak gain index
    peak_idx = 0
    for i in range(1, n):
        if gains_dbi[i] > gains_dbi[peak_idx]:
            peak_idx = i

    peak_gain = gains_dbi[peak_idx]
    peak_angle = angles_deg[peak_idx]
    threshold_level = peak_gain - threshold_db

    # Determine angular step (assume roughly uniform spacing)
    steps = []
    for i in range(1, n):
        step = abs(angles_deg[i] - angles_deg[i - 1])
        if step > 0:
            steps.append(step)
    if not steps:
        raise ValueError("All angles are identical; cannot compute beamwidth")
    angular_step = min(steps)

    # Determine if pattern is circular (wraps around 360°)
    min_angle = min(angles_deg)
    max_angle = max(angles_deg)
    full_span = max_angle - min_angle
    is_circular = full_span > 0 and abs(full_span - 360.0) < angular_step * 2

    # Compute angular offset from peak for each sample, accounting for wrapping.
    # For circular patterns, offsets are in [-180, 180] relative to peak.
    # For non-circular, offsets are just the difference.
    def _offset_from_peak(idx: int) -> float:
        """Compute angular offset from peak for sample at given index."""
        diff = angles_deg[idx] - peak_angle
        if is_circular:
            # Normalize to [-180, 180]
            while diff > 180.0:
                diff -= 360.0
            while diff < -180.0:
                diff += 360.0
        return diff

    # Walk left from peak (negative offsets, increasingly negative)
    left_offset: Optional[float] = None
    for step_count in range(1, n):
        idx = (peak_idx - step_count) % n
        idx_next = (peak_idx - step_count + 1) % n  # one step closer to peak

        if gains_dbi[idx] <= threshold_level:
            # Crossing between idx (below threshold) and idx_next (above threshold)
            offset_below = _offset_from_peak(idx)
            offset_above = _offset_from_peak(idx_next)

            # Ensure offset_below < offset_above (below is further left)
            if is_circular and offset_below > offset_above:
                offset_below -= 360.0

            left_offset = _interpolate_crossing_offset(
                offset_below,
                gains_dbi[idx],
                offset_above,
                gains_dbi[idx_next],
                threshold_level,
            )
            break

    # Walk right from peak (positive offsets, increasingly positive)
    right_offset: Optional[float] = None
    for step_count in range(1, n):
        idx = (peak_idx + step_count) % n
        idx_prev = (peak_idx + step_count - 1) % n  # one step closer to peak

        if gains_dbi[idx] <= threshold_level:
            # Crossing between idx_prev (above threshold) and idx (below threshold)
            offset_above = _offset_from_peak(idx_prev)
            offset_below = _offset_from_peak(idx)

            # Ensure offset_above < offset_below (below is further right)
            if is_circular and offset_below < offset_above:
                offset_below += 360.0

            right_offset = _interpolate_crossing_offset(
                offset_above,
                gains_dbi[idx_prev],
                offset_below,
                gains_dbi[idx],
                threshold_level,
            )
            break

    # Check if crossings were found
    if left_offset is None or right_offset is None:
        raise ValueError("No identifiable main lobe")

    # Beamwidth is the distance from left crossing to right crossing
    # left_offset is negative (to the left of peak), right_offset is positive
    beamwidth = right_offset - left_offset

    # Sanity check: beamwidth should be positive
    if beamwidth <= 0:
        raise ValueError("No identifiable main lobe")

    # Check for insufficient resolution
    warnings: list[str] = []
    if beamwidth <= angular_step:
        beamwidth = angular_step
        warnings.append(
            "Beamwidth approximately equals angular resolution; "
            "results may be imprecise"
        )

    return BeamwidthResult(
        beamwidth_deg=beamwidth,
        peak_gain_dbi=peak_gain,
        peak_angle_deg=peak_angle,
        warnings=warnings,
    )
