"""Property-based tests for frequency specification point generation (Property 5).

Tests that _resolve_frequencies() correctly converts FrequencySpec objects
into the expected list of frequency values.
"""

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nec2_mcp_server.models import FrequencySpec, FrequencySweep
from nec2_mcp_server.model_manager import _resolve_frequencies


# =============================================================================
# Property 5: Frequency specification produces correct simulation points
# Feature: nec2-mcp-server, Property 5
# =============================================================================


@given(
    freq=st.floats(min_value=0.001, max_value=50000.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_single_frequency_returns_single_element_list(freq):
    """A single frequency spec produces a list containing exactly that frequency.

    **Validates: Requirements 2.1, 2.2, 2.3**
    """
    spec = FrequencySpec(single_mhz=freq)
    result = _resolve_frequencies(spec)

    assert result == [freq]
    assert len(result) == 1


@given(
    freqs=st.lists(
        st.floats(min_value=0.001, max_value=50000.0, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=100,
    ),
)
@settings(max_examples=100)
def test_list_frequency_returns_same_list(freqs):
    """A list frequency spec produces the same list of frequencies.

    **Validates: Requirements 2.1, 2.2, 2.3**
    """
    spec = FrequencySpec(list_mhz=freqs)
    result = _resolve_frequencies(spec)

    assert result == freqs
    assert len(result) == len(freqs)


@given(
    start=st.floats(min_value=0.1, max_value=1000.0, allow_nan=False, allow_infinity=False),
    step=st.floats(min_value=0.01, max_value=100.0, allow_nan=False, allow_infinity=False),
    num_steps=st.integers(min_value=0, max_value=99),
)
@settings(max_examples=100)
def test_sweep_produces_correct_frequency_sequence(start, step, num_steps):
    """A sweep spec produces frequencies {start, start+s, start+2s, ...} up to stop.

    The count matches int((stop - start) / step) + 1.

    **Validates: Requirements 2.1, 2.2, 2.3**
    """
    stop = start + num_steps * step

    # Ensure we don't exceed the 1000-point limit from the model validator
    expected_count = num_steps + 1
    assume(expected_count <= 1000)
    assume(stop > 0)

    sweep = FrequencySweep(start_mhz=start, stop_mhz=stop, step_mhz=step)
    spec = FrequencySpec(sweep=sweep)
    result = _resolve_frequencies(spec)

    # Verify count matches expected
    assert len(result) == expected_count

    # Verify first frequency is start
    assert abs(result[0] - start) < 1e-6

    # Verify last frequency is approximately stop
    if expected_count > 1:
        assert abs(result[-1] - stop) < step * 1e-6

    # Verify spacing between consecutive frequencies is approximately step
    for i in range(1, len(result)):
        spacing = result[i] - result[i - 1]
        assert abs(spacing - step) < step * 1e-6


@given(
    start=st.floats(min_value=0.1, max_value=100.0, allow_nan=False, allow_infinity=False),
    step=st.floats(min_value=0.1, max_value=10.0, allow_nan=False, allow_infinity=False),
    num_steps=st.integers(min_value=2, max_value=20),
    extra_fraction=st.floats(min_value=0.1, max_value=0.9, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_sweep_non_exact_stop_includes_endpoint(start, step, num_steps, extra_fraction):
    """When stop doesn't land exactly on a step, the sweep still includes stop.

    The final interval may be shorter than step_mhz (inclusive endpoint behavior).

    **Validates: Requirements 2.1, 2.2, 2.3**
    """
    # Create a stop that doesn't land exactly on a step boundary
    stop = start + num_steps * step + extra_fraction * step

    assume(stop > 0)
    assume(stop <= 10000.0)

    sweep = FrequencySweep(start_mhz=start, stop_mhz=stop, step_mhz=step)
    spec = FrequencySpec(sweep=sweep)
    result = _resolve_frequencies(spec)

    # The result should include stop as the final point
    assert abs(result[-1] - stop) < 1e-6

    # First frequency is start
    assert abs(result[0] - start) < 1e-6

    # All intermediate spacings (except possibly the last) should be step
    for i in range(1, len(result) - 1):
        spacing = result[i] - result[i - 1]
        assert abs(spacing - step) < step * 1e-6

    # The last spacing should be <= step (may be shorter due to inclusive endpoint)
    if len(result) > 1:
        last_spacing = result[-1] - result[-2]
        assert last_spacing > 0
        assert last_spacing <= step + step * 1e-6


@given(
    start=st.floats(min_value=0.1, max_value=500.0, allow_nan=False, allow_infinity=False),
    step=st.floats(min_value=0.1, max_value=50.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_sweep_start_equals_stop_produces_single_point(start, step):
    """When start == stop, the sweep produces exactly one frequency point.

    **Validates: Requirements 2.1, 2.2, 2.3**
    """
    sweep = FrequencySweep(start_mhz=start, stop_mhz=start, step_mhz=step)
    spec = FrequencySpec(sweep=sweep)
    result = _resolve_frequencies(spec)

    assert len(result) == 1
    assert abs(result[0] - start) < 1e-6
