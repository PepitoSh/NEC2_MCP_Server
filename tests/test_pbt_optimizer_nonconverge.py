# Feature: analysis-visualization, Property 16: Optimizer Non-Convergence Returns Best
"""Property-based test: When max_iterations is very small (e.g., 2) and tolerance is
tiny, result.converged == False but result.optimal_value still holds the best value seen.

**Validates: Requirements 6.8**
"""

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.optimizer import golden_section_search


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(
    c=st.floats(min_value=-10.0, max_value=10.0),
    left_margin=st.floats(min_value=5.0, max_value=50.0),
    right_margin=st.floats(min_value=5.0, max_value=50.0),
    max_iter=st.integers(min_value=1, max_value=3),
)
def test_nonconvergence_when_few_iterations(c, left_margin, right_margin, max_iter):
    """Property: When max_iterations is very small and tolerance is tiny,
    converged=False.

    **Validates: Requirements 6.8**
    """
    a = c - left_margin
    b = c + right_margin
    tolerance = 1e-12  # Impossibly tight for 1-3 iterations

    def objective(x):
        return (x - c) ** 2

    result = golden_section_search(
        objective=objective,
        a=a,
        b=b,
        tolerance=tolerance,
        max_iterations=max_iter,
    )

    assert result.converged is False, (
        f"Expected non-convergence with max_iter={max_iter} and tolerance={tolerance}"
    )


@settings(max_examples=50)
@given(
    c=st.floats(min_value=-10.0, max_value=10.0),
    left_margin=st.floats(min_value=5.0, max_value=50.0),
    right_margin=st.floats(min_value=5.0, max_value=50.0),
    max_iter=st.integers(min_value=1, max_value=3),
)
def test_nonconvergence_returns_best_value(c, left_margin, right_margin, max_iter):
    """Property: Even when not converged, result returns the best value found.

    **Validates: Requirements 6.8**
    """
    a = c - left_margin
    b = c + right_margin
    tolerance = 1e-12
    penalty_value = 999.0

    def objective(x):
        return (x - c) ** 2

    result = golden_section_search(
        objective=objective,
        a=a,
        b=b,
        tolerance=tolerance,
        max_iterations=max_iter,
        penalty_value=penalty_value,
    )

    # The best metric should be less than or equal to the penalty value
    assert result.achieved_metric <= penalty_value, (
        f"achieved_metric={result.achieved_metric} should be <= penalty_value={penalty_value}"
    )

    # The optimal_value should produce achieved_metric
    expected_metric = (result.optimal_value - c) ** 2
    assert abs(result.achieved_metric - expected_metric) < 1e-10, (
        f"achieved_metric={result.achieved_metric} doesn't match "
        f"f(optimal_value)={(result.optimal_value - c) ** 2}"
    )
