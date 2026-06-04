# Feature: analysis-visualization, Property 13: Optimizer Convergence
"""Property-based test: For any quadratic f(x) = (x - c)^2 with minimum in [a,b],
golden_section_search converges. When converged=True, the optimal_value is within
tolerance of the true minimum.

**Validates: Requirements 6.1, 6.7, 6.13**
"""

import hypothesis.strategies as st
from hypothesis import given, settings, assume

from nec2_mcp_server.optimizer import golden_section_search


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def quadratic_problem(draw):
    """Generate a quadratic optimization problem f(x) = (x - c)^2."""
    c = draw(st.floats(min_value=-100.0, max_value=100.0))
    left_margin = draw(st.floats(min_value=0.1, max_value=50.0))
    right_margin = draw(st.floats(min_value=0.1, max_value=50.0))

    a = c - left_margin
    b = c + right_margin
    tolerance = draw(st.floats(min_value=1e-6, max_value=0.1))

    return c, a, b, tolerance


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(problem=quadratic_problem())
def test_optimizer_converges_on_quadratic(problem):
    """Property: For any quadratic f(x) = (x - c)^2 with minimum in [a,b],
    golden_section_search converges with sufficient iterations.

    **Validates: Requirements 6.1, 6.7, 6.13**
    """
    c, a, b, tolerance = problem

    def objective(x):
        return (x - c) ** 2

    result = golden_section_search(
        objective=objective,
        a=a,
        b=b,
        tolerance=tolerance,
        max_iterations=200,
    )

    assert result.converged is True, (
        f"Expected convergence for quadratic with c={c}, "
        f"interval=[{a}, {b}], tolerance={tolerance}, "
        f"but got converged=False after {result.iterations} iterations"
    )


@settings(max_examples=50)
@given(problem=quadratic_problem())
def test_optimizer_result_within_tolerance(problem):
    """Property: When converged, optimal_value is within tolerance of the true minimum.

    **Validates: Requirements 6.1, 6.7, 6.13**
    """
    c, a, b, tolerance = problem

    def objective(x):
        return (x - c) ** 2

    result = golden_section_search(
        objective=objective,
        a=a,
        b=b,
        tolerance=tolerance,
        max_iterations=200,
    )

    assume(result.converged)

    assert abs(result.optimal_value - c) < tolerance + 1e-10, (
        f"Optimal value {result.optimal_value} is not within tolerance "
        f"{tolerance} of true minimum {c}."
    )


@settings(max_examples=50)
@given(problem=quadratic_problem())
def test_optimizer_achieved_metric_near_zero(problem):
    """Property: For a quadratic centered at c, achieved_metric should be near 0
    when converged.

    **Validates: Requirements 6.1, 6.7, 6.13**
    """
    c, a, b, tolerance = problem

    def objective(x):
        return (x - c) ** 2

    result = golden_section_search(
        objective=objective,
        a=a,
        b=b,
        tolerance=tolerance,
        max_iterations=200,
    )

    assume(result.converged)

    assert result.achieved_metric < tolerance ** 2 + 1e-10, (
        f"Achieved metric {result.achieved_metric} should be near 0 for "
        f"converged quadratic (tolerance={tolerance})"
    )
