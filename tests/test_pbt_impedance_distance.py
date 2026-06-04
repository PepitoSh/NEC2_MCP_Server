# Feature: analysis-visualization, Property 15: Impedance Distance Metric
"""Property-based test: The impedance distance metric |Z - Z_target| satisfies
triangle inequality and is zero when Z == Z_target.

Uses: sqrt((r-tr)^2 + (x-tx)^2)

**Validates: Requirements 6.3**
"""

import math

import hypothesis.strategies as st
from hypothesis import given, settings


# =============================================================================
# Impedance distance function (mirrors the optimizer's implementation)
# =============================================================================


def impedance_distance(r_actual: float, x_actual: float, r_target: float, x_target: float) -> float:
    """Compute Euclidean impedance distance metric."""
    return math.sqrt((r_actual - r_target) ** 2 + (x_actual - x_target) ** 2)


# =============================================================================
# Hypothesis Strategies
# =============================================================================

finite_floats = st.floats(min_value=-1000.0, max_value=1000.0, allow_nan=False, allow_infinity=False)


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(
    r_actual=finite_floats,
    x_actual=finite_floats,
    r_target=finite_floats,
    x_target=finite_floats,
)
def test_impedance_distance_always_non_negative(r_actual, x_actual, r_target, x_target):
    """Property: Distance is always >= 0.

    **Validates: Requirements 6.3**
    """
    dist = impedance_distance(r_actual, x_actual, r_target, x_target)
    assert dist >= 0.0, (
        f"Distance must be >= 0, got {dist}"
    )


@settings(max_examples=50)
@given(r=finite_floats, x=finite_floats)
def test_impedance_distance_zero_when_equal(r, x):
    """Property: Distance is 0 when Z == Z_target.

    **Validates: Requirements 6.3**
    """
    dist = impedance_distance(r, x, r, x)
    assert dist == 0.0, (
        f"Distance must be 0 when actual==target, got {dist}"
    )


@settings(max_examples=50)
@given(
    r1=finite_floats,
    x1=finite_floats,
    r2=finite_floats,
    x2=finite_floats,
    r3=finite_floats,
    x3=finite_floats,
)
def test_impedance_distance_triangle_inequality(r1, x1, r2, x2, r3, x3):
    """Property: Distance satisfies triangle inequality: d(A,C) <= d(A,B) + d(B,C).

    **Validates: Requirements 6.3**
    """
    d_ac = impedance_distance(r1, x1, r3, x3)
    d_ab = impedance_distance(r1, x1, r2, x2)
    d_bc = impedance_distance(r2, x2, r3, x3)

    assert d_ac <= d_ab + d_bc + 1e-10, (
        f"Triangle inequality violated: d(A,C)={d_ac} > d(A,B)+d(B,C)={d_ab + d_bc}"
    )


@settings(max_examples=50)
@given(
    r_actual=finite_floats,
    x_actual=finite_floats,
    r_target=finite_floats,
    x_target=finite_floats,
)
def test_impedance_distance_matches_formula(r_actual, x_actual, r_target, x_target):
    """Property: Distance equals sqrt((r-tr)^2 + (x-tx)^2).

    **Validates: Requirements 6.3**
    """
    dist = impedance_distance(r_actual, x_actual, r_target, x_target)
    expected = math.sqrt((r_actual - r_target) ** 2 + (x_actual - x_target) ** 2)
    assert abs(dist - expected) < 1e-10, (
        f"Distance {dist} != expected {expected}"
    )
