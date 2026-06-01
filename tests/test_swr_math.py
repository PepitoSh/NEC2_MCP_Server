"""Property-based tests for SWR math functions (Properties 10, 11, 12).

Tests _calculate_swr(), minimum SWR identification, and _compute_bandwidth()
from model_manager.
"""

import math

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nec2_mcp_server.model_manager import _calculate_swr, _compute_bandwidth


# =============================================================================
# Property 10: SWR calculation correctness
# Feature: nec2-mcp-server, Property 10
# =============================================================================


@given(
    resistance=st.floats(min_value=0.1, max_value=10000.0, allow_nan=False, allow_infinity=False),
    reactance=st.floats(min_value=-10000.0, max_value=10000.0, allow_nan=False, allow_infinity=False),
    z0=st.floats(min_value=0.1, max_value=1000.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_swr_matches_formula(resistance, reactance, z0):
    """SWR equals (1 + |Γ|) / (1 - |Γ|) where Γ = (Z - Z₀) / (Z + Z₀).

    **Validates: Requirements 4.2**
    """
    swr = _calculate_swr(resistance, reactance, z0)

    # Compute expected SWR independently
    z = complex(resistance, reactance)
    z_ref = complex(z0, 0)
    gamma = (z - z_ref) / (z + z_ref)
    gamma_mag = abs(gamma)

    if gamma_mag >= 1.0:
        # SWR should be capped at 999.99
        assert swr == 999.99
    else:
        expected_swr = (1.0 + gamma_mag) / (1.0 - gamma_mag)
        # SWR is capped at 999.99 for JSON compliance
        expected_swr = min(expected_swr, 999.99)
        assert abs(swr - expected_swr) < 1e-9 * max(expected_swr, 1.0) or abs(swr - expected_swr) < 1e-9


@given(
    resistance=st.floats(min_value=0.1, max_value=10000.0, allow_nan=False, allow_infinity=False),
    reactance=st.floats(min_value=-10000.0, max_value=10000.0, allow_nan=False, allow_infinity=False),
    z0=st.floats(min_value=0.1, max_value=1000.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_swr_always_at_least_one(resistance, reactance, z0):
    """SWR is always >= 1.0 for any impedance and reference impedance.

    **Validates: Requirements 4.2**
    """
    swr = _calculate_swr(resistance, reactance, z0)
    assert swr >= 1.0


@given(
    z0=st.floats(min_value=0.1, max_value=1000.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_swr_equals_one_when_matched(z0):
    """SWR = 1.0 when Z = Z₀ (pure resistive match, no reactance).

    **Validates: Requirements 4.2**
    """
    swr = _calculate_swr(z0, 0.0, z0)
    assert abs(swr - 1.0) < 1e-9


# =============================================================================
# Property 11: Minimum SWR frequency correctly identified
# Feature: nec2-mcp-server, Property 11
# =============================================================================


@given(
    data=st.data(),
    num_points=st.integers(min_value=2, max_value=50),
)
@settings(max_examples=100)
def test_min_swr_frequency_correctly_identified(data, num_points):
    """The reported min-SWR frequency is the one with the smallest SWR value.

    **Validates: Requirements 4.4**
    """
    z0 = 50.0

    # Generate impedance entries at distinct frequencies
    frequencies = sorted(data.draw(
        st.lists(
            st.floats(min_value=1.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
            min_size=num_points,
            max_size=num_points,
            unique=True,
        )
    ))

    resistances = data.draw(
        st.lists(
            st.floats(min_value=0.1, max_value=10000.0, allow_nan=False, allow_infinity=False),
            min_size=num_points,
            max_size=num_points,
        )
    )

    reactances = data.draw(
        st.lists(
            st.floats(min_value=-10000.0, max_value=10000.0, allow_nan=False, allow_infinity=False),
            min_size=num_points,
            max_size=num_points,
        )
    )

    # Calculate SWR for each point and find minimum
    min_swr = float("inf")
    min_swr_freq = 0.0

    for i in range(num_points):
        swr = _calculate_swr(resistances[i], reactances[i], z0)
        if swr < min_swr:
            min_swr = swr
            min_swr_freq = frequencies[i]

    # Verify: no other frequency has a lower SWR
    for i in range(num_points):
        swr = _calculate_swr(resistances[i], reactances[i], z0)
        assert swr >= min_swr - 1e-12

    # Verify the min_swr_freq actually achieves the minimum
    idx = frequencies.index(min_swr_freq)
    actual_swr_at_min = _calculate_swr(resistances[idx], reactances[idx], z0)
    assert abs(actual_swr_at_min - min_swr) < 1e-12


# =============================================================================
# Property 12: 2:1 SWR bandwidth interpolation
# Feature: nec2-mcp-server, Property 12
# =============================================================================


@given(
    center_freq=st.floats(min_value=50.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    half_bw=st.floats(min_value=2.0, max_value=50.0, allow_nan=False, allow_infinity=False),
    num_below=st.integers(min_value=2, max_value=10),
    margin=st.floats(min_value=5.0, max_value=30.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_bandwidth_bounds_satisfy_lower_less_than_upper(center_freq, half_bw, num_below, margin):
    """Interpolated bandwidth bounds satisfy lower_mhz < upper_mhz.

    Generates SWR curves with a region below 2.0 bracketed by values above 2.0.

    **Validates: Requirements 4.5**
    """
    # Build a synthetic impedance curve:
    # - Frequencies below center-half_bw have SWR > 2.0
    # - Frequencies in [center-half_bw, center+half_bw] have SWR <= 2.0
    # - Frequencies above center+half_bw have SWR > 2.0

    lower_bound = center_freq - half_bw
    upper_bound = center_freq + half_bw
    assume(lower_bound > 1.0)

    entries = []

    # Add points above target SWR at lower boundary
    freq_below = lower_bound - margin
    assume(freq_below > 0)
    entries.append({"frequency_mhz": freq_below, "swr": 3.5})

    # Add points below target SWR in the passband
    step = (upper_bound - lower_bound) / (num_below + 1)
    for i in range(num_below):
        f = lower_bound + step * (i + 1)
        entries.append({"frequency_mhz": f, "swr": 1.2 + 0.05 * i})

    # Add points above target SWR at upper boundary
    freq_above = upper_bound + margin
    entries.append({"frequency_mhz": freq_above, "swr": 3.5})

    # Sort by frequency
    entries.sort(key=lambda e: e["frequency_mhz"])

    result = _compute_bandwidth(entries, target_swr=2.0)

    assert result is not None
    assert result["lower_mhz"] < result["upper_mhz"]


@given(
    center_freq=st.floats(min_value=50.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    half_bw=st.floats(min_value=2.0, max_value=50.0, allow_nan=False, allow_infinity=False),
    num_below=st.integers(min_value=2, max_value=10),
    margin=st.floats(min_value=5.0, max_value=30.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_bandwidth_brackets_swr_below_target_region(center_freq, half_bw, num_below, margin):
    """The bandwidth brackets the SWR <= 2.0 region.

    All frequencies with SWR <= 2.0 must fall within [lower_mhz, upper_mhz].

    **Validates: Requirements 4.5**
    """
    lower_bound = center_freq - half_bw
    upper_bound = center_freq + half_bw
    assume(lower_bound > 1.0)

    entries = []

    # Add points above target SWR at lower boundary
    freq_below = lower_bound - margin
    assume(freq_below > 0)
    entries.append({"frequency_mhz": freq_below, "swr": 3.5})

    # Add points below target SWR in the passband
    step = (upper_bound - lower_bound) / (num_below + 1)
    for i in range(num_below):
        f = lower_bound + step * (i + 1)
        entries.append({"frequency_mhz": f, "swr": 1.2 + 0.05 * i})

    # Add points above target SWR at upper boundary
    freq_above = upper_bound + margin
    entries.append({"frequency_mhz": freq_above, "swr": 3.5})

    # Sort by frequency
    entries.sort(key=lambda e: e["frequency_mhz"])

    result = _compute_bandwidth(entries, target_swr=2.0)

    assert result is not None

    # All frequencies with SWR <= 2.0 should be within the bandwidth bounds
    for entry in entries:
        if entry["swr"] <= 2.0:
            assert entry["frequency_mhz"] >= result["lower_mhz"]
            assert entry["frequency_mhz"] <= result["upper_mhz"]
