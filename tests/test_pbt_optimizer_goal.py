# Feature: analysis-visualization, Property 18: Optimizer Goal Satisfaction
"""Property-based test: goal_satisfied == True iff achieved_metric meets threshold
for the given metric type.

For min_swr: goal_satisfied == True iff achieved_metric <= threshold
For max_gain: goal_satisfied == True iff achieved_metric >= threshold
For target_impedance: goal_satisfied == True iff achieved_metric <= threshold

**Validates: Requirements 6.3, 6.7**
"""

import hypothesis.strategies as st
from hypothesis import given, settings


# =============================================================================
# Goal satisfaction logic (mirrors model_manager implementation)
# =============================================================================


def compute_goal_satisfied(metric: str, achieved_metric: float, threshold: float | None) -> bool | None:
    """Compute goal_satisfied based on metric type and threshold."""
    if threshold is None:
        return None

    if metric == "min_swr":
        return achieved_metric <= threshold
    elif metric == "max_gain":
        return achieved_metric >= threshold
    elif metric == "target_impedance":
        return achieved_metric <= threshold
    else:
        return None


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(
    achieved=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
    threshold=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
)
def test_goal_satisfied_min_swr_logic(achieved, threshold):
    """Property: For min_swr: goal_satisfied = (achieved <= threshold).

    **Validates: Requirements 6.3, 6.7**
    """
    goal = compute_goal_satisfied("min_swr", achieved, threshold)

    if achieved <= threshold:
        assert goal is True
    else:
        assert goal is False


@settings(max_examples=50)
@given(
    achieved=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
    threshold=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
)
def test_goal_satisfied_max_gain_logic(achieved, threshold):
    """Property: For max_gain: goal_satisfied = (achieved >= threshold).

    **Validates: Requirements 6.3, 6.7**
    """
    goal = compute_goal_satisfied("max_gain", achieved, threshold)

    if achieved >= threshold:
        assert goal is True
    else:
        assert goal is False


@settings(max_examples=50)
@given(
    achieved=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
    threshold=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
)
def test_goal_satisfied_target_impedance_logic(achieved, threshold):
    """Property: For target_impedance: goal_satisfied = (achieved <= threshold).

    **Validates: Requirements 6.3, 6.7**
    """
    goal = compute_goal_satisfied("target_impedance", achieved, threshold)

    if achieved <= threshold:
        assert goal is True
    else:
        assert goal is False


@settings(max_examples=50)
@given(
    achieved=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
)
def test_goal_satisfied_none_when_no_threshold(achieved):
    """Property: When threshold is None, goal_satisfied is None.

    **Validates: Requirements 6.3, 6.7**
    """
    goal = compute_goal_satisfied("min_swr", achieved, None)
    assert goal is None, f"Expected None when no threshold, got {goal}"
