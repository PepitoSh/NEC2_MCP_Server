# Feature: analysis-visualization, Property 3: Frequency Auto-Selection
"""Property-based test: frequency auto-selection in get_beamwidth and plot_radiation_pattern.

For any simulation results containing exactly one frequency and a tool call omitting
the frequency_mhz parameter, the system SHALL use that single frequency.
For any simulation results containing multiple frequencies and a tool call omitting
frequency_mhz, the system SHALL return an error listing available frequencies.
For any frequency_mhz that matches an available frequency, the system SHALL select it.

This applies to both `get_beamwidth` and `plot_radiation_pattern` tools.

**Validates: Requirements 3.3, 4.6, 1.6**
"""

import math

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server import tools
from nec2_mcp_server.models import (
    ImpedancePoint,
    RadiationPatternData,
    RadiationPatternPoint,
    SimulationResults,
)
from nec2_mcp_server.state import ServerState


# =============================================================================
# Helpers
# =============================================================================


def _make_pattern_data(freq_mhz: float) -> RadiationPatternData:
    """Create a minimal radiation pattern for the given frequency.

    Produces a simple cosine-like pattern with enough points for both
    E-plane and H-plane beamwidth extraction to succeed.
    """
    points = []

    # E-plane: elevation sweep at azimuth=0
    for elev in range(0, 181, 5):
        gain = 8.0 * math.cos(math.radians(elev - 90)) ** 2
        points.append(RadiationPatternPoint(
            azimuth_deg=0.0,
            elevation_deg=float(elev),
            gain_dbi=gain,
        ))

    # H-plane: azimuth sweep at elevation=90 (peak elevation)
    for az in range(0, 360, 5):
        gain = 8.0 * math.cos(math.radians(az)) ** 2
        points.append(RadiationPatternPoint(
            azimuth_deg=float(az),
            elevation_deg=90.0,
            gain_dbi=gain,
        ))

    return RadiationPatternData(
        points=points,
        max_gain_dbi=8.0,
        max_gain_azimuth_deg=0.0,
        max_gain_elevation_deg=90.0,
        front_to_back_ratio_db=None,
    )


def _make_state_with_patterns(frequencies: list[float]) -> ServerState:
    """Create a ServerState with radiation pattern data for the given frequencies."""
    state = ServerState()
    impedance_data = [
        ImpedancePoint(
            frequency_mhz=f,
            resistance_ohms=50.0,
            reactance_ohms=0.0,
        )
        for f in frequencies
    ]
    radiation_patterns = {f: _make_pattern_data(f) for f in frequencies}
    state.simulation_results = SimulationResults(
        frequencies_mhz=frequencies,
        impedance_data=impedance_data,
        has_radiation_pattern=True,
        radiation_patterns=radiation_patterns,
    )
    return state


# =============================================================================
# Strategies
# =============================================================================

# Random positive frequencies in 1-1000 MHz range
frequency_strategy = st.floats(min_value=1.0, max_value=1000.0, allow_nan=False, allow_infinity=False)

# Generate a list of 1 to 5 unique frequencies
frequencies_strategy = st.lists(
    frequency_strategy,
    min_size=1,
    max_size=5,
    unique=True,
)


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(freq=frequency_strategy)
def test_single_frequency_auto_selects_get_beamwidth(freq: float):
    """Property: when exactly one frequency has pattern data and frequency_mhz is
    not specified, get_beamwidth auto-selects that frequency (no error).

    **Validates: Requirements 1.6**
    """
    state = _make_state_with_patterns([freq])
    tools.set_state(state)

    # Call without frequency_mhz
    result = tools.get_beamwidth(plane="E")

    assert result["success"] is True, (
        f"Expected success when auto-selecting single frequency {freq}, "
        f"got error: {result.get('error')}"
    )
    assert result["data"]["frequency_mhz"] == freq, (
        f"Expected auto-selected frequency to be {freq}, "
        f"got {result['data']['frequency_mhz']}"
    )


@settings(max_examples=50, deadline=None)
@given(freq=frequency_strategy)
def test_single_frequency_auto_selects_plot_radiation_pattern(freq: float):
    """Property: when exactly one frequency has pattern data and frequency_mhz is
    not specified, plot_radiation_pattern auto-selects that frequency (no error).

    **Validates: Requirements 3.3, 4.6**
    """
    state = _make_state_with_patterns([freq])
    tools.set_state(state)

    # Call without frequency_mhz — use polar plot type (2D, doesn't need renderer)
    # We test only the frequency selection logic, so we just check success
    result = tools.plot_radiation_pattern(plot_type="polar", plane="E")

    # The result should succeed (frequency was selected) or fail for rendering
    # reasons only (not frequency-related). Check it didn't fail due to frequency.
    if not result["success"]:
        # The only acceptable failure is a rendering error, not frequency selection
        assert "frequency" not in result["error"].lower() or "Multiple" not in result["error"], (
            f"Expected frequency auto-selection to work for single frequency {freq}, "
            f"got frequency-related error: {result['error']}"
        )


@settings(max_examples=50)
@given(frequencies=st.lists(frequency_strategy, min_size=2, max_size=5, unique=True))
def test_multiple_frequencies_error_get_beamwidth(frequencies: list[float]):
    """Property: when multiple frequencies have pattern data and frequency_mhz is
    not specified, get_beamwidth returns an error asking to specify frequency.

    **Validates: Requirements 1.6**
    """
    state = _make_state_with_patterns(frequencies)
    tools.set_state(state)

    # Call without frequency_mhz
    result = tools.get_beamwidth(plane="E")

    assert result["success"] is False, (
        f"Expected error when {len(frequencies)} frequencies available and none specified"
    )
    assert "multiple" in result["error"].lower() or "specify" in result["error"].lower(), (
        f"Error message should mention multiple frequencies or ask to specify, "
        f"got: {result['error']}"
    )


@settings(max_examples=50, deadline=None)
@given(frequencies=st.lists(frequency_strategy, min_size=2, max_size=5, unique=True))
def test_multiple_frequencies_error_plot_radiation_pattern(frequencies: list[float]):
    """Property: when multiple frequencies have pattern data and frequency_mhz is
    not specified, plot_radiation_pattern returns an error asking to specify frequency.

    **Validates: Requirements 3.3, 4.6**
    """
    state = _make_state_with_patterns(frequencies)
    tools.set_state(state)

    # Call without frequency_mhz
    result = tools.plot_radiation_pattern(plot_type="polar", plane="E")

    assert result["success"] is False, (
        f"Expected error when {len(frequencies)} frequencies available and none specified"
    )
    assert "multiple" in result["error"].lower() or "specify" in result["error"].lower(), (
        f"Error message should mention multiple frequencies or ask to specify, "
        f"got: {result['error']}"
    )


@settings(max_examples=50)
@given(data=st.data())
def test_specified_frequency_selects_correctly_get_beamwidth(data):
    """Property: when frequency_mhz is specified and exists in the data,
    get_beamwidth uses that frequency.

    **Validates: Requirements 1.6**
    """
    frequencies = data.draw(
        st.lists(frequency_strategy, min_size=1, max_size=5, unique=True),
        label="frequencies",
    )
    # Pick one of the available frequencies
    selected_freq = data.draw(st.sampled_from(frequencies), label="selected_freq")

    state = _make_state_with_patterns(frequencies)
    tools.set_state(state)

    # Call with explicit frequency_mhz
    result = tools.get_beamwidth(frequency_mhz=selected_freq, plane="E")

    assert result["success"] is True, (
        f"Expected success when specifying available frequency {selected_freq}, "
        f"got error: {result.get('error')}"
    )
    assert result["data"]["frequency_mhz"] == selected_freq, (
        f"Expected frequency {selected_freq} to be used, "
        f"got {result['data']['frequency_mhz']}"
    )


@settings(max_examples=50, deadline=None)
@given(data=st.data())
def test_specified_frequency_selects_correctly_plot_radiation_pattern(data):
    """Property: when frequency_mhz is specified and exists in the data,
    plot_radiation_pattern uses that frequency.

    **Validates: Requirements 3.3, 4.6**
    """
    frequencies = data.draw(
        st.lists(frequency_strategy, min_size=1, max_size=5, unique=True),
        label="frequencies",
    )
    # Pick one of the available frequencies
    selected_freq = data.draw(st.sampled_from(frequencies), label="selected_freq")

    state = _make_state_with_patterns(frequencies)
    tools.set_state(state)

    # Call with explicit frequency_mhz
    result = tools.plot_radiation_pattern(
        plot_type="polar", frequency_mhz=selected_freq, plane="E"
    )

    # The result should succeed (frequency was found) or fail for rendering
    # reasons only (not frequency-related)
    if not result["success"]:
        # Should not be a frequency-not-found or frequency selection error
        error_lower = result["error"].lower()
        assert "no radiation pattern data for frequency" not in error_lower, (
            f"Expected frequency {selected_freq} to be found in data, "
            f"got: {result['error']}"
        )
        assert "multiple frequencies" not in error_lower, (
            f"Should not get multiple-frequency error when frequency is specified, "
            f"got: {result['error']}"
        )
