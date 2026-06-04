# Feature: analysis-visualization, Property 17: Optimizer Penalty Values on Failure
"""Property-based test: When objective always raises, the result uses penalty_value
for achieved_metric and warnings are non-empty.

**Validates: Requirements 6.12**
"""

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.optimizer import golden_section_search


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(
    a=st.floats(min_value=-50.0, max_value=-0.1),
    width=st.floats(min_value=1.0, max_value=100.0),
    penalty=st.floats(min_value=100.0, max_value=99999.0),
    max_iter=st.integers(min_value=3, max_value=20),
)
def test_all_failures_get_penalty_value(a, width, penalty, max_iter):
    """Property: When objective always raises, achieved_metric equals penalty_value.

    **Validates: Requirements 6.12**
    """
    b = a + width

    def always_fail(x):
        raise RuntimeError("Simulation failed")

    result = golden_section_search(
        objective=always_fail,
        a=a,
        b=b,
        tolerance=0.001,
        max_iterations=max_iter,
        penalty_value=penalty,
    )

    assert result.achieved_metric == penalty, (
        f"When all evaluations fail, achieved_metric should be penalty_value={penalty}, "
        f"got {result.achieved_metric}"
    )


@settings(max_examples=50)
@given(
    a=st.floats(min_value=-50.0, max_value=-0.1),
    width=st.floats(min_value=1.0, max_value=100.0),
    penalty=st.floats(min_value=100.0, max_value=99999.0),
    max_iter=st.integers(min_value=3, max_value=20),
)
def test_all_failures_produce_warnings(a, width, penalty, max_iter):
    """Property: When objective always raises, warnings list is non-empty.

    **Validates: Requirements 6.12**
    """
    b = a + width

    def always_fail(x):
        raise RuntimeError("Simulation failed")

    result = golden_section_search(
        objective=always_fail,
        a=a,
        b=b,
        tolerance=0.001,
        max_iterations=max_iter,
        penalty_value=penalty,
    )

    assert len(result.warnings) > 0, (
        "When all evaluations fail, warnings must be non-empty"
    )
