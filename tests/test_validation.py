"""Property-based tests for validation models (Properties 1, 2, 4, 6).

Uses Hypothesis to generate valid and invalid inputs and verify that
Pydantic validation accepts/rejects them correctly.
"""

import math

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st
from pydantic import ValidationError

from nec2_mcp_server.models import (
    WireDefinition,
    ExcitationSource,
    LoadingElement,
    GroundModel,
    CreateAntennaModelInput,
    FrequencySpec,
    FrequencySweep,
)


# =============================================================================
# Strategies
# =============================================================================

# Finite floats suitable for coordinates
finite_floats = st.floats(
    min_value=-1e6, max_value=1e6, allow_nan=False, allow_infinity=False
)

# Positive finite floats for radius
positive_finite_floats = st.floats(
    min_value=1e-10, max_value=1e3, allow_nan=False, allow_infinity=False
)

# Valid segment counts
valid_segments = st.integers(min_value=1, max_value=2000)


# =============================================================================
# Property 1: Wire validation accepts valid and rejects invalid
# Feature: nec2-mcp-server, Property 1: Wire validation accepts valid and rejects invalid
# =============================================================================


@given(
    x1=finite_floats,
    y1=finite_floats,
    z1=finite_floats,
    x2=finite_floats,
    y2=finite_floats,
    z2=finite_floats,
    segments=valid_segments,
    radius=positive_finite_floats,
)
@settings(max_examples=100)
def test_valid_wire_accepted(x1, y1, z1, x2, y2, z2, segments, radius):
    """Valid wires with finite coords, valid segments, positive radius, and non-zero length are accepted."""
    # Feature: nec2-mcp-server, Property 1: Wire validation accepts valid and rejects invalid
    # **Validates: Requirements 1.2, 1.8**

    # Ensure non-zero length
    length = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2)
    assume(length > 0)

    wire = WireDefinition(
        x1=x1, y1=y1, z1=z1, x2=x2, y2=y2, z2=z2, segments=segments, radius=radius
    )
    assert wire.segments >= 1
    assert wire.segments <= 2000
    assert wire.radius > 0


@given(
    x1=finite_floats,
    y1=finite_floats,
    z1=finite_floats,
    segments=valid_segments,
    radius=positive_finite_floats,
)
@settings(max_examples=100)
def test_zero_length_wire_rejected(x1, y1, z1, segments, radius):
    """Wires with identical start and end points (zero length) are rejected."""
    # Feature: nec2-mcp-server, Property 1: Wire validation accepts valid and rejects invalid
    # **Validates: Requirements 1.2, 1.8**

    with pytest.raises(ValidationError) as exc_info:
        WireDefinition(
            x1=x1, y1=y1, z1=z1, x2=x1, y2=y1, z2=z1, segments=segments, radius=radius
        )
    assert "non-zero length" in str(exc_info.value).lower() or "length" in str(exc_info.value).lower()


@given(
    coord_value=st.sampled_from([float("inf"), float("-inf"), float("nan")]),
    coord_index=st.integers(min_value=0, max_value=5),
)
@settings(max_examples=100)
def test_infinite_nan_coordinates_rejected(coord_value, coord_index):
    """Wires with infinite or NaN coordinates are rejected."""
    # Feature: nec2-mcp-server, Property 1: Wire validation accepts valid and rejects invalid
    # **Validates: Requirements 1.2, 1.8**

    coords = [0.0, 0.0, 0.0, 0.0, 0.0, 1.0]  # valid base wire
    coords[coord_index] = coord_value

    with pytest.raises(ValidationError):
        WireDefinition(
            x1=coords[0], y1=coords[1], z1=coords[2],
            x2=coords[3], y2=coords[4], z2=coords[5],
            segments=10, radius=0.001,
        )


@given(segments=st.one_of(st.integers(max_value=0), st.integers(min_value=2001, max_value=10000)))
@settings(max_examples=100)
def test_invalid_segments_rejected(segments):
    """Wires with segments <= 0 or > 2000 are rejected."""
    # Feature: nec2-mcp-server, Property 1: Wire validation accepts valid and rejects invalid
    # **Validates: Requirements 1.2, 1.8**

    with pytest.raises(ValidationError):
        WireDefinition(
            x1=0.0, y1=0.0, z1=0.0, x2=0.0, y2=0.0, z2=1.0,
            segments=segments, radius=0.001,
        )


@given(
    radius=st.one_of(
        st.just(0.0),
        st.floats(max_value=-1e-10, allow_nan=False, allow_infinity=False),
        st.just(float("inf")),
        st.just(float("-inf")),
        st.just(float("nan")),
    )
)
@settings(max_examples=100)
def test_invalid_radius_rejected(radius):
    """Wires with zero, negative, infinite, or NaN radius are rejected."""
    # Feature: nec2-mcp-server, Property 1: Wire validation accepts valid and rejects invalid
    # **Validates: Requirements 1.2, 1.8**

    with pytest.raises(ValidationError):
        WireDefinition(
            x1=0.0, y1=0.0, z1=0.0, x2=0.0, y2=0.0, z2=1.0,
            segments=10, radius=radius,
        )


# =============================================================================
# Property 2: Reference validation for sources and loads
# Feature: nec2-mcp-server, Property 2: Reference validation for sources and loads
# =============================================================================


@given(
    num_wires=st.integers(min_value=1, max_value=10),
    data=st.data(),
)
@settings(max_examples=100)
def test_valid_source_references_accepted(num_wires, data):
    """Sources with valid wire_index and segment_index are accepted."""
    # Feature: nec2-mcp-server, Property 2: Reference validation for sources and loads
    # **Validates: Requirements 1.3, 1.4, 1.10**

    # Generate wires with varying segment counts
    segment_counts = data.draw(
        st.lists(
            st.integers(min_value=1, max_value=50),
            min_size=num_wires,
            max_size=num_wires,
        )
    )

    wires = [
        WireDefinition(
            x1=0.0, y1=0.0, z1=float(i),
            x2=0.0, y2=0.0, z2=float(i) + 1.0,
            segments=seg_count, radius=0.001,
        )
        for i, seg_count in enumerate(segment_counts)
    ]

    # Generate a valid source reference
    wire_idx = data.draw(st.integers(min_value=0, max_value=num_wires - 1))
    seg_idx = data.draw(st.integers(min_value=1, max_value=segment_counts[wire_idx]))

    model = CreateAntennaModelInput(
        wires=wires,
        sources=[ExcitationSource(wire_index=wire_idx, segment_index=seg_idx)],
    )
    assert model.sources[0].wire_index == wire_idx
    assert model.sources[0].segment_index == seg_idx


@given(
    num_wires=st.integers(min_value=1, max_value=10),
    data=st.data(),
)
@settings(max_examples=100)
def test_invalid_source_wire_index_rejected(num_wires, data):
    """Sources with wire_index >= number of wires are rejected."""
    # Feature: nec2-mcp-server, Property 2: Reference validation for sources and loads
    # **Validates: Requirements 1.3, 1.4, 1.10**

    segment_counts = data.draw(
        st.lists(
            st.integers(min_value=1, max_value=50),
            min_size=num_wires,
            max_size=num_wires,
        )
    )

    wires = [
        WireDefinition(
            x1=0.0, y1=0.0, z1=float(i),
            x2=0.0, y2=0.0, z2=float(i) + 1.0,
            segments=seg_count, radius=0.001,
        )
        for i, seg_count in enumerate(segment_counts)
    ]

    # Invalid wire_index: >= num_wires
    invalid_wire_idx = data.draw(st.integers(min_value=num_wires, max_value=num_wires + 100))

    with pytest.raises(ValidationError) as exc_info:
        CreateAntennaModelInput(
            wires=wires,
            sources=[ExcitationSource(wire_index=invalid_wire_idx, segment_index=1)],
        )
    assert "wire_index" in str(exc_info.value).lower() or "out of range" in str(exc_info.value).lower()


@given(
    num_wires=st.integers(min_value=1, max_value=10),
    data=st.data(),
)
@settings(max_examples=100)
def test_invalid_source_segment_index_rejected(num_wires, data):
    """Sources with segment_index > wire's segment count are rejected."""
    # Feature: nec2-mcp-server, Property 2: Reference validation for sources and loads
    # **Validates: Requirements 1.3, 1.4, 1.10**

    segment_counts = data.draw(
        st.lists(
            st.integers(min_value=1, max_value=50),
            min_size=num_wires,
            max_size=num_wires,
        )
    )

    wires = [
        WireDefinition(
            x1=0.0, y1=0.0, z1=float(i),
            x2=0.0, y2=0.0, z2=float(i) + 1.0,
            segments=seg_count, radius=0.001,
        )
        for i, seg_count in enumerate(segment_counts)
    ]

    # Pick a valid wire, then an invalid segment index
    wire_idx = data.draw(st.integers(min_value=0, max_value=num_wires - 1))
    invalid_seg_idx = data.draw(
        st.integers(min_value=segment_counts[wire_idx] + 1, max_value=segment_counts[wire_idx] + 100)
    )

    with pytest.raises(ValidationError) as exc_info:
        CreateAntennaModelInput(
            wires=wires,
            sources=[ExcitationSource(wire_index=wire_idx, segment_index=invalid_seg_idx)],
        )
    assert "segment_index" in str(exc_info.value).lower() or "segment" in str(exc_info.value).lower()


@given(
    num_wires=st.integers(min_value=1, max_value=10),
    data=st.data(),
)
@settings(max_examples=100)
def test_valid_load_references_accepted(num_wires, data):
    """Loads with valid wire_index and segment_index are accepted."""
    # Feature: nec2-mcp-server, Property 2: Reference validation for sources and loads
    # **Validates: Requirements 1.3, 1.4, 1.10**

    segment_counts = data.draw(
        st.lists(
            st.integers(min_value=1, max_value=50),
            min_size=num_wires,
            max_size=num_wires,
        )
    )

    wires = [
        WireDefinition(
            x1=0.0, y1=0.0, z1=float(i),
            x2=0.0, y2=0.0, z2=float(i) + 1.0,
            segments=seg_count, radius=0.001,
        )
        for i, seg_count in enumerate(segment_counts)
    ]

    # Generate a valid load reference
    wire_idx = data.draw(st.integers(min_value=0, max_value=num_wires - 1))
    seg_idx = data.draw(st.integers(min_value=1, max_value=segment_counts[wire_idx]))

    model = CreateAntennaModelInput(
        wires=wires,
        sources=[ExcitationSource(wire_index=0, segment_index=1)],
        loads=[LoadingElement(wire_index=wire_idx, segment_index=seg_idx)],
    )
    assert model.loads[0].wire_index == wire_idx
    assert model.loads[0].segment_index == seg_idx


@given(
    num_wires=st.integers(min_value=1, max_value=10),
    data=st.data(),
)
@settings(max_examples=100)
def test_invalid_load_references_rejected(num_wires, data):
    """Loads with invalid wire_index or segment_index are rejected."""
    # Feature: nec2-mcp-server, Property 2: Reference validation for sources and loads
    # **Validates: Requirements 1.3, 1.4, 1.10**

    segment_counts = data.draw(
        st.lists(
            st.integers(min_value=1, max_value=50),
            min_size=num_wires,
            max_size=num_wires,
        )
    )

    wires = [
        WireDefinition(
            x1=0.0, y1=0.0, z1=float(i),
            x2=0.0, y2=0.0, z2=float(i) + 1.0,
            segments=seg_count, radius=0.001,
        )
        for i, seg_count in enumerate(segment_counts)
    ]

    # Choose between invalid wire_index or invalid segment_index
    use_invalid_wire = data.draw(st.booleans())

    if use_invalid_wire:
        invalid_wire_idx = data.draw(st.integers(min_value=num_wires, max_value=num_wires + 100))
        load = LoadingElement(wire_index=invalid_wire_idx, segment_index=1)
    else:
        wire_idx = data.draw(st.integers(min_value=0, max_value=num_wires - 1))
        invalid_seg_idx = data.draw(
            st.integers(min_value=segment_counts[wire_idx] + 1, max_value=segment_counts[wire_idx] + 100)
        )
        load = LoadingElement(wire_index=wire_idx, segment_index=invalid_seg_idx)

    with pytest.raises(ValidationError):
        CreateAntennaModelInput(
            wires=wires,
            sources=[ExcitationSource(wire_index=0, segment_index=1)],
            loads=[load],
        )


# =============================================================================
# Property 4: Real ground parameter validation
# Feature: nec2-mcp-server, Property 4: Real ground parameter validation
# =============================================================================


@given(
    conductivity=st.floats(min_value=1e-10, max_value=1e6, allow_nan=False, allow_infinity=False),
    dielectric=st.floats(min_value=1.0, max_value=1e6, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_valid_real_ground_accepted(conductivity, dielectric):
    """Real ground with conductivity > 0 and dielectric_constant >= 1.0 is accepted."""
    # Feature: nec2-mcp-server, Property 4: Real ground parameter validation
    # **Validates: Requirements 1.7, 1.11**

    ground = GroundModel(
        type="real",
        conductivity=conductivity,
        dielectric_constant=dielectric,
    )
    assert ground.conductivity > 0
    assert ground.dielectric_constant >= 1.0


@given(
    conductivity=st.one_of(
        st.just(0.0),
        st.floats(max_value=-1e-10, allow_nan=False, allow_infinity=False),
    ),
    dielectric=st.floats(min_value=1.0, max_value=1e6, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_real_ground_invalid_conductivity_rejected(conductivity, dielectric):
    """Real ground with conductivity <= 0 is rejected."""
    # Feature: nec2-mcp-server, Property 4: Real ground parameter validation
    # **Validates: Requirements 1.7, 1.11**

    with pytest.raises(ValidationError) as exc_info:
        GroundModel(
            type="real",
            conductivity=conductivity,
            dielectric_constant=dielectric,
        )
    assert "conductivity" in str(exc_info.value).lower()


@given(
    conductivity=st.floats(min_value=1e-10, max_value=1e6, allow_nan=False, allow_infinity=False),
    dielectric=st.floats(max_value=0.999, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_real_ground_invalid_dielectric_rejected(conductivity, dielectric):
    """Real ground with dielectric_constant < 1.0 is rejected."""
    # Feature: nec2-mcp-server, Property 4: Real ground parameter validation
    # **Validates: Requirements 1.7, 1.11**

    with pytest.raises(ValidationError) as exc_info:
        GroundModel(
            type="real",
            conductivity=conductivity,
            dielectric_constant=dielectric,
        )
    assert "dielectric" in str(exc_info.value).lower()


@given(
    conductivity=st.floats(min_value=1e-10, max_value=1e6, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_real_ground_missing_dielectric_rejected(conductivity):
    """Real ground with missing dielectric_constant is rejected."""
    # Feature: nec2-mcp-server, Property 4: Real ground parameter validation
    # **Validates: Requirements 1.7, 1.11**

    with pytest.raises(ValidationError) as exc_info:
        GroundModel(
            type="real",
            conductivity=conductivity,
            dielectric_constant=None,
        )
    assert "dielectric" in str(exc_info.value).lower()


@given(
    dielectric=st.floats(min_value=1.0, max_value=1e6, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_real_ground_missing_conductivity_rejected(dielectric):
    """Real ground with missing conductivity is rejected."""
    # Feature: nec2-mcp-server, Property 4: Real ground parameter validation
    # **Validates: Requirements 1.7, 1.11**

    with pytest.raises(ValidationError) as exc_info:
        GroundModel(
            type="real",
            conductivity=None,
            dielectric_constant=dielectric,
        )
    assert "conductivity" in str(exc_info.value).lower()


# =============================================================================
# Property 6: Invalid frequencies are rejected
# Feature: nec2-mcp-server, Property 6: Invalid frequencies are rejected
# =============================================================================


@given(
    freq=st.one_of(
        st.just(0.0),
        st.floats(max_value=-1e-10, allow_nan=False, allow_infinity=False),
    )
)
@settings(max_examples=100)
def test_zero_negative_single_frequency_rejected(freq):
    """Zero or negative single frequencies are rejected."""
    # Feature: nec2-mcp-server, Property 6: Invalid frequencies are rejected
    # **Validates: Requirements 2.2, 2.5, 2.6, 2.7, 2.8**

    with pytest.raises(ValidationError):
        FrequencySpec(single_mhz=freq)


@settings(max_examples=100)
@given(data=st.data())
def test_empty_frequency_list_rejected(data):
    """Empty frequency lists are rejected."""
    # Feature: nec2-mcp-server, Property 6: Invalid frequencies are rejected
    # **Validates: Requirements 2.2, 2.5, 2.6, 2.7, 2.8**

    with pytest.raises(ValidationError) as exc_info:
        FrequencySpec(list_mhz=[])
    assert "empty" in str(exc_info.value).lower() or "list_mhz" in str(exc_info.value).lower()


@given(
    valid_freqs=st.lists(
        st.floats(min_value=0.1, max_value=1000.0, allow_nan=False, allow_infinity=False),
        min_size=0,
        max_size=5,
    ),
    negative_freq=st.floats(max_value=-1e-10, allow_nan=False, allow_infinity=False),
    insert_pos=st.integers(min_value=0, max_value=5),
)
@settings(max_examples=100)
def test_frequency_list_with_negative_values_rejected(valid_freqs, negative_freq, insert_pos):
    """Frequency lists containing negative values are rejected."""
    # Feature: nec2-mcp-server, Property 6: Invalid frequencies are rejected
    # **Validates: Requirements 2.2, 2.5, 2.6, 2.7, 2.8**

    # Insert a negative frequency into the list
    freq_list = list(valid_freqs)
    pos = min(insert_pos, len(freq_list))
    freq_list.insert(pos, negative_freq)

    with pytest.raises(ValidationError):
        FrequencySpec(list_mhz=freq_list)


@given(
    start=st.floats(min_value=10.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
    offset=st.floats(min_value=0.1, max_value=500.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_sweep_start_greater_than_stop_rejected(start, offset):
    """Sweeps with start_mhz > stop_mhz are rejected."""
    # Feature: nec2-mcp-server, Property 6: Invalid frequencies are rejected
    # **Validates: Requirements 2.2, 2.5, 2.6, 2.7, 2.8**

    stop = start - offset  # Ensure start > stop
    assume(stop > 0)  # stop must still be positive for the validator to reach the start>stop check

    with pytest.raises(ValidationError):
        FrequencySweep(start_mhz=start, stop_mhz=stop, step_mhz=1.0)


@given(
    step=st.one_of(
        st.just(0.0),
        st.floats(max_value=-1e-10, allow_nan=False, allow_infinity=False),
    )
)
@settings(max_examples=100)
def test_sweep_non_positive_step_rejected(step):
    """Sweeps with step_mhz <= 0 are rejected."""
    # Feature: nec2-mcp-server, Property 6: Invalid frequencies are rejected
    # **Validates: Requirements 2.2, 2.5, 2.6, 2.7, 2.8**

    with pytest.raises(ValidationError):
        FrequencySweep(start_mhz=100.0, stop_mhz=200.0, step_mhz=step)


@given(
    start=st.floats(min_value=1.0, max_value=100.0, allow_nan=False, allow_infinity=False),
    stop=st.floats(min_value=500.0, max_value=10000.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_sweep_exceeding_1000_points_rejected(start, stop):
    """Sweeps producing more than 1000 frequency points are rejected."""
    # Feature: nec2-mcp-server, Property 6: Invalid frequencies are rejected
    # **Validates: Requirements 2.2, 2.5, 2.6, 2.7, 2.8**

    # Choose a step small enough to produce > 1000 points
    range_mhz = stop - start
    # step that would produce > 1000 points: step < range / 999
    step = range_mhz / 1500.0  # guarantees > 1000 points
    assume(step > 0)

    # Verify this would actually produce > 1000 points
    num_points = int(range_mhz / step) + 1
    assume(num_points > 1000)

    with pytest.raises(ValidationError) as exc_info:
        FrequencySweep(start_mhz=start, stop_mhz=stop, step_mhz=step)
    assert "1000" in str(exc_info.value) or "points" in str(exc_info.value).lower()
