# Feature: analysis-visualization, Property 2: Beamwidth Input Validation
"""Property-based test: GetBeamwidthInput validates threshold_db, plane, and
frequency_mhz parameters correctly — accepting valid values and rejecting
invalid ones with appropriate errors.

**Validates: Requirements 1.3, 1.10, 1.11**
"""

import math

import hypothesis.strategies as st
from hypothesis import given, settings
from pydantic import ValidationError

from nec2_mcp_server.models import GetBeamwidthInput


# =============================================================================
# Strategies
# =============================================================================

# Valid threshold_db: (0, 40]
valid_threshold_db = st.floats(
    min_value=1e-10,
    max_value=40.0,
    allow_nan=False,
    allow_infinity=False,
).filter(lambda x: x > 0)

# Invalid threshold_db: <= 0
invalid_threshold_db_low = st.floats(
    max_value=0.0,
    allow_nan=False,
    allow_infinity=False,
)

# Invalid threshold_db: > 40
invalid_threshold_db_high = st.floats(
    min_value=40.0 + 1e-10,
    max_value=1e6,
    allow_nan=False,
    allow_infinity=False,
).filter(lambda x: x > 40.0)

# Invalid threshold_db: NaN or Inf
invalid_threshold_db_special = st.sampled_from([float("nan"), float("inf"), float("-inf")])

# Valid plane values
valid_plane = st.sampled_from(["E", "H", "both"])

# Invalid plane values — text that is NOT one of the valid values
invalid_plane = st.text(
    min_size=1,
    max_size=20,
    alphabet=st.characters(whitelist_categories=("L", "N", "P")),
).filter(lambda x: x not in {"E", "H", "both"})

# Valid frequency_mhz: positive finite float or None
valid_frequency_mhz = st.one_of(
    st.none(),
    st.floats(min_value=1e-10, max_value=1e6, allow_nan=False, allow_infinity=False).filter(
        lambda x: x > 0
    ),
)

# Invalid frequency_mhz: <= 0, NaN, or Inf
invalid_frequency_mhz_nonpositive = st.floats(
    max_value=0.0,
    allow_nan=False,
    allow_infinity=False,
)

invalid_frequency_mhz_special = st.sampled_from([float("nan"), float("inf"), float("-inf")])


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=100)
@given(threshold=invalid_threshold_db_low)
def test_threshold_db_rejects_zero_or_negative(threshold: float):
    """Any threshold_db <= 0 raises ValidationError from GetBeamwidthInput.

    **Validates: Requirements 1.11**
    """
    try:
        GetBeamwidthInput(threshold_db=threshold)
        # If we get here, the model didn't reject it — fail
        assert False, f"Expected ValidationError for threshold_db={threshold}"
    except ValidationError:
        pass


@settings(max_examples=100)
@given(threshold=invalid_threshold_db_high)
def test_threshold_db_rejects_above_40(threshold: float):
    """Any threshold_db > 40 raises ValidationError from GetBeamwidthInput.

    **Validates: Requirements 1.11**
    """
    try:
        GetBeamwidthInput(threshold_db=threshold)
        assert False, f"Expected ValidationError for threshold_db={threshold}"
    except ValidationError:
        pass


@settings(max_examples=100)
@given(threshold=invalid_threshold_db_special)
def test_threshold_db_rejects_nan_and_inf(threshold: float):
    """Any threshold_db that is NaN or Inf raises ValidationError.

    **Validates: Requirements 1.11**
    """
    try:
        GetBeamwidthInput(threshold_db=threshold)
        assert False, f"Expected ValidationError for threshold_db={threshold}"
    except ValidationError:
        pass


@settings(max_examples=100)
@given(plane=invalid_plane)
def test_plane_rejects_invalid_values(plane: str):
    """Any plane not in {"E", "H", "both"} raises ValidationError.

    **Validates: Requirements 1.10**
    """
    try:
        GetBeamwidthInput(plane=plane)
        assert False, f"Expected ValidationError for plane={plane!r}"
    except ValidationError:
        pass


@settings(max_examples=100)
@given(freq=invalid_frequency_mhz_nonpositive)
def test_frequency_mhz_rejects_nonpositive(freq: float):
    """Any frequency_mhz <= 0 raises ValidationError.

    **Validates: Requirements 1.3**
    """
    try:
        GetBeamwidthInput(frequency_mhz=freq)
        assert False, f"Expected ValidationError for frequency_mhz={freq}"
    except ValidationError:
        pass


@settings(max_examples=100)
@given(freq=invalid_frequency_mhz_special)
def test_frequency_mhz_rejects_nan_and_inf(freq: float):
    """Any frequency_mhz that is NaN or Inf raises ValidationError.

    **Validates: Requirements 1.3**
    """
    try:
        GetBeamwidthInput(frequency_mhz=freq)
        assert False, f"Expected ValidationError for frequency_mhz={freq}"
    except ValidationError:
        pass


@settings(max_examples=100)
@given(
    threshold=valid_threshold_db,
    plane=valid_plane,
    freq=valid_frequency_mhz,
)
def test_valid_inputs_always_succeed(threshold: float, plane: str, freq):
    """Valid inputs (threshold_db in (0, 40], plane in allowed set,
    frequency_mhz > 0 or None) always succeed validation.

    **Validates: Requirements 1.3, 1.10, 1.11**
    """
    model = GetBeamwidthInput(
        threshold_db=threshold,
        plane=plane,
        frequency_mhz=freq,
    )
    assert model.threshold_db == threshold
    assert model.plane == plane
    assert model.frequency_mhz == freq
