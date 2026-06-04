# Feature: analysis-visualization, Property 14: Optimizer Input Validation
"""Property-based test: OptimizeAntennaInput rejects invalid bounds, max_iterations,
tolerance, metric values, and missing target_real for target_impedance.

**Validates: Requirements 6.2, 6.4, 6.5, 6.10, 6.11**
"""

import hypothesis.strategies as st
from hypothesis import given, settings, assume
from pydantic import ValidationError
import pytest

from nec2_mcp_server.models import (
    OptimizeAntennaInput,
    OptimizeAntennaParameterSpec,
    OptimizeAntennaTargetSpec,
)


# =============================================================================
# Helper
# =============================================================================

def _valid_target():
    """Return a minimal valid target specification."""
    return OptimizeAntennaTargetSpec(
        metric="min_swr",
        frequency_mhz=146.0,
    )


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(
    lower=st.floats(min_value=-100.0, max_value=100.0, allow_nan=False, allow_infinity=False),
    upper=st.floats(min_value=-100.0, max_value=100.0, allow_nan=False, allow_infinity=False),
)
def test_bounds_lower_ge_upper_rejected(lower, upper):
    """Property: OptimizeAntennaInput rejects bounds[0] >= bounds[1].

    **Validates: Requirements 6.2, 6.11**
    """
    assume(lower >= upper)

    with pytest.raises(ValidationError):
        OptimizeAntennaParameterSpec(
            wire_index=0,
            property="length",
            bounds=(lower, upper),
        )


@settings(max_examples=50)
@given(max_iter=st.integers(min_value=-1000, max_value=0))
def test_max_iterations_less_than_1_rejected(max_iter):
    """Property: Rejects max_iterations < 1.

    **Validates: Requirements 6.5**
    """
    with pytest.raises(ValidationError):
        OptimizeAntennaInput(
            parameter=OptimizeAntennaParameterSpec(
                wire_index=0,
                property="length",
                bounds=(0.1, 1.0),
            ),
            target=_valid_target(),
            max_iterations=max_iter,
        )


@settings(max_examples=50)
@given(max_iter=st.integers(min_value=501, max_value=10000))
def test_max_iterations_greater_than_500_rejected(max_iter):
    """Property: Rejects max_iterations > 500.

    **Validates: Requirements 6.5**
    """
    with pytest.raises(ValidationError):
        OptimizeAntennaInput(
            parameter=OptimizeAntennaParameterSpec(
                wire_index=0,
                property="length",
                bounds=(0.1, 1.0),
            ),
            target=_valid_target(),
            max_iterations=max_iter,
        )


@settings(max_examples=50)
@given(tol=st.floats(min_value=-100.0, max_value=0.0, allow_nan=False, allow_infinity=False))
def test_tolerance_le_zero_rejected(tol):
    """Property: Rejects tolerance <= 0.

    **Validates: Requirements 6.4**
    """
    with pytest.raises(ValidationError):
        OptimizeAntennaInput(
            parameter=OptimizeAntennaParameterSpec(
                wire_index=0,
                property="length",
                bounds=(0.1, 1.0),
            ),
            target=_valid_target(),
            tolerance=tol,
        )


@settings(max_examples=50)
@given(
    metric=st.text(
        alphabet=st.characters(whitelist_categories=("L", "N")),
        min_size=1,
        max_size=20,
    ).filter(lambda s: s not in ("min_swr", "max_gain", "target_impedance"))
)
def test_invalid_metric_rejected(metric):
    """Property: Invalid metric values are rejected.

    **Validates: Requirements 6.2**
    """
    with pytest.raises(ValidationError):
        OptimizeAntennaTargetSpec(
            metric=metric,
            frequency_mhz=146.0,
        )


def test_target_impedance_missing_target_real_rejected():
    """Property: target_impedance without target_real is rejected.

    **Validates: Requirements 6.2**
    """
    with pytest.raises(ValidationError):
        OptimizeAntennaTargetSpec(
            metric="target_impedance",
            frequency_mhz=146.0,
            target_real=None,
            target_imag=0.0,
        )


def test_target_impedance_missing_target_imag_rejected():
    """Property: target_impedance without target_imag is rejected.

    **Validates: Requirements 6.2**
    """
    with pytest.raises(ValidationError):
        OptimizeAntennaTargetSpec(
            metric="target_impedance",
            frequency_mhz=146.0,
            target_real=50.0,
            target_imag=None,
        )


@settings(max_examples=50)
@given(
    wire_idx=st.integers(min_value=0, max_value=100),
    lower=st.floats(min_value=-50.0, max_value=49.0, allow_nan=False, allow_infinity=False),
    margin=st.floats(min_value=0.01, max_value=50.0, allow_nan=False, allow_infinity=False),
    tol=st.floats(min_value=0.0001, max_value=1.0, allow_nan=False, allow_infinity=False),
    max_iter=st.integers(min_value=1, max_value=500),
)
def test_valid_inputs_always_succeed(wire_idx, lower, margin, tol, max_iter):
    """Property: Valid inputs always succeed validation.

    **Validates: Requirements 6.2, 6.4, 6.5, 6.10, 6.11**
    """
    upper = lower + margin

    input_model = OptimizeAntennaInput(
        parameter=OptimizeAntennaParameterSpec(
            wire_index=wire_idx,
            property="length",
            bounds=(lower, upper),
        ),
        target=_valid_target(),
        tolerance=tol,
        max_iterations=max_iter,
    )

    assert input_model.parameter.wire_index == wire_idx
    assert input_model.tolerance == tol
    assert input_model.max_iterations == max_iter
