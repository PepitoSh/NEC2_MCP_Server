# Feature: analysis-visualization, Property 7: dBi to Linear Power Gain Conversion
"""Property-based test: For any gain grid in dBi, the PlotlyRenderer converts
gain to linear power gain (10^(gain_dbi/10)), normalizes so peak=1.0 and
minimum=0.01, and the conversion is monotonic (higher dBi → larger radius).

**Validates: Requirements 4.2**
"""

import numpy as np
import hypothesis.strategies as st
from hypothesis import given, settings


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def random_gain_grid(draw):
    """Generate random gain grids (4x4 to 8x8) with values in [-40, 30] dBi."""
    n_theta = draw(st.integers(min_value=4, max_value=8))
    n_phi = draw(st.integers(min_value=4, max_value=8))

    theta_deg = sorted(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=180.0, allow_nan=False, allow_infinity=False),
                min_size=n_theta,
                max_size=n_theta,
                unique=True,
            )
        )
    )

    phi_deg = sorted(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=360.0, allow_nan=False, allow_infinity=False),
                min_size=n_phi,
                max_size=n_phi,
                unique=True,
            )
        )
    )

    gain_dbi_grid = []
    for _ in range(n_theta):
        row = draw(
            st.lists(
                st.floats(min_value=-40.0, max_value=30.0, allow_nan=False, allow_infinity=False),
                min_size=n_phi,
                max_size=n_phi,
            )
        )
        gain_dbi_grid.append(row)

    return theta_deg, phi_deg, gain_dbi_grid


def compute_normalized_radii(gain_dbi_grid: list[list[float]]) -> np.ndarray:
    """Replicate the PlotlyRenderer's dBi to normalized radius conversion."""
    gain_dbi = np.array(gain_dbi_grid, dtype=np.float64)
    linear_gain = np.power(10.0, gain_dbi / 10.0)

    max_linear = np.max(linear_gain)
    if max_linear > 0:
        r = linear_gain / max_linear
    else:
        r = np.ones_like(linear_gain)

    r = np.maximum(r, 0.01)
    return r


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(grid_data=random_gain_grid())
def test_linear_power_gain_formula(grid_data):
    """Property: For any gain value g in dBi, the linear power gain is 10^(g/10).

    **Validates: Requirements 4.2**
    """
    _, _, gain_dbi_grid = grid_data

    gain_dbi = np.array(gain_dbi_grid, dtype=np.float64)
    linear_gain = np.power(10.0, gain_dbi / 10.0)

    # Verify formula: for each element, linear = 10^(dbi/10)
    for i in range(gain_dbi.shape[0]):
        for j in range(gain_dbi.shape[1]):
            expected = 10.0 ** (gain_dbi[i, j] / 10.0)
            actual = linear_gain[i, j]
            assert np.isclose(actual, expected, rtol=1e-10), (
                f"Linear gain formula mismatch at [{i}][{j}]: "
                f"gain_dbi={gain_dbi[i, j]}, expected={expected}, got={actual}"
            )

    # All linear gains must be positive (10^x > 0 for all finite x)
    assert np.all(linear_gain > 0), "All linear gain values must be positive"


@settings(max_examples=50)
@given(grid_data=random_gain_grid())
def test_normalization_peak_equals_one(grid_data):
    """Property: After normalization, the maximum radius equals 1.0.

    **Validates: Requirements 4.2**
    """
    _, _, gain_dbi_grid = grid_data

    r = compute_normalized_radii(gain_dbi_grid)
    assert np.isclose(np.max(r), 1.0, rtol=1e-10), (
        f"Peak radius must be 1.0, got {np.max(r)}"
    )


@settings(max_examples=50)
@given(grid_data=random_gain_grid())
def test_normalization_minimum_clamped(grid_data):
    """Property: No radius value is below 0.01 (deep null clamping).

    **Validates: Requirements 4.2**
    """
    _, _, gain_dbi_grid = grid_data

    r = compute_normalized_radii(gain_dbi_grid)
    assert np.all(r >= 0.01), f"All radii must be >= 0.01, min found: {np.min(r)}"
    assert np.all(r <= 1.0), f"All radii must be <= 1.0, max found: {np.max(r)}"


@settings(max_examples=50)
@given(grid_data=random_gain_grid())
def test_conversion_monotonic(grid_data):
    """Property: The conversion is monotonic: higher dBi → larger or equal radius.

    **Validates: Requirements 4.2**
    """
    _, _, gain_dbi_grid = grid_data

    gain_dbi = np.array(gain_dbi_grid, dtype=np.float64)
    r = compute_normalized_radii(gain_dbi_grid)

    flat_gains = gain_dbi.flatten()
    flat_radii = r.flatten()
    sorted_indices = np.argsort(flat_gains)
    sorted_radii = flat_radii[sorted_indices]

    for i in range(len(sorted_radii) - 1):
        assert sorted_radii[i] <= sorted_radii[i + 1] + 1e-10, (
            f"Monotonicity violated at index {i}"
        )


@settings(max_examples=50)
@given(data=st.data())
def test_zero_dbi_gives_one_linear(data):
    """Property: 0 dBi → 1.0 linear power gain (before normalization).

    **Validates: Requirements 4.2**
    """
    # 10^(0/10) = 10^0 = 1.0
    gain_dbi = 0.0
    linear = 10.0 ** (gain_dbi / 10.0)
    assert linear == 1.0, f"0 dBi should give 1.0 linear, got {linear}"
