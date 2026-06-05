# Feature: nec-file-load-save, Property 1: Native Format Round-Trip Fidelity
"""Property-based test: serialize_native → deserialize_native preserves all
model data and simulation results with exact double-precision equality.

Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5, 1.9
"""

import math

import hypothesis.strategies as st
from hypothesis import assume, given, settings, HealthCheck

from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    GroundModel,
    ImpedancePoint,
    LoadingElement,
    NativeMetadataInput,
    RadiationPatternData,
    RadiationPatternPoint,
    SimulationResults,
    WireDefinition,
)
from nec2_mcp_server.native_serializer import deserialize_native, serialize_native


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def valid_wire(draw):
    """Generate a valid WireDefinition with non-zero length."""
    coords = [
        draw(
            st.floats(
                min_value=-1000,
                max_value=1000,
                allow_nan=False,
                allow_infinity=False,
            )
        )
        for _ in range(6)
    ]
    x1, y1, z1, x2, y2, z2 = coords
    # Ensure non-zero length
    assume(math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2) > 1e-10)
    segments = draw(st.integers(min_value=1, max_value=2000))
    radius = draw(
        st.floats(min_value=1e-10, max_value=1.0, allow_nan=False, allow_infinity=False)
    )
    return WireDefinition(
        x1=x1, y1=y1, z1=z1, x2=x2, y2=y2, z2=z2, segments=segments, radius=radius
    )


@st.composite
def valid_model_input(draw):
    """Generate a valid CreateAntennaModelInput."""
    wires = draw(st.lists(valid_wire(), min_size=1, max_size=5))

    # Generate sources referencing valid wires
    sources = []
    for _ in range(draw(st.integers(1, 3))):
        wire_idx = draw(st.integers(0, len(wires) - 1))
        seg_idx = draw(st.integers(1, wires[wire_idx].segments))
        v_real = draw(st.floats(-100, 100, allow_nan=False, allow_infinity=False))
        v_imag = draw(st.floats(-100, 100, allow_nan=False, allow_infinity=False))
        sources.append(
            ExcitationSource(
                wire_index=wire_idx,
                segment_index=seg_idx,
                voltage_real=v_real,
                voltage_imag=v_imag,
            )
        )

    # Optional loads
    loads = None
    if draw(st.booleans()):
        loads = []
        for _ in range(draw(st.integers(1, 3))):
            wire_idx = draw(st.integers(0, len(wires) - 1))
            seg_idx = draw(st.integers(1, wires[wire_idx].segments))
            loads.append(
                LoadingElement(
                    wire_index=wire_idx,
                    segment_index=seg_idx,
                    resistance=draw(
                        st.floats(-1000, 1000, allow_nan=False, allow_infinity=False)
                    ),
                    inductance=draw(
                        st.floats(-1, 1, allow_nan=False, allow_infinity=False)
                    ),
                    capacitance=draw(
                        st.floats(-1e-6, 1e-6, allow_nan=False, allow_infinity=False)
                    ),
                )
            )

    # Optional ground
    ground = None
    if draw(st.booleans()):
        ground_type = draw(st.sampled_from(["free_space", "perfect", "real"]))
        if ground_type == "real":
            ground = GroundModel(
                type="real",
                conductivity=draw(
                    st.floats(1e-6, 1.0, allow_nan=False, allow_infinity=False)
                ),
                dielectric_constant=draw(
                    st.floats(1.0, 100.0, allow_nan=False, allow_infinity=False)
                ),
            )
        else:
            ground = GroundModel(type=ground_type)

    return CreateAntennaModelInput(
        wires=wires, sources=sources, loads=loads, ground=ground
    )


@st.composite
def valid_simulation_results(draw, model_input):
    """Generate SimulationResults consistent with model."""
    n_freqs = draw(st.integers(1, 5))
    freqs = sorted(
        [
            draw(st.floats(1.0, 1000.0, allow_nan=False, allow_infinity=False))
            for _ in range(n_freqs)
        ]
    )

    impedance_data = []
    for f in freqs:
        impedance_data.append(
            ImpedancePoint(
                frequency_mhz=f,
                resistance_ohms=draw(
                    st.floats(1, 500, allow_nan=False, allow_infinity=False)
                ),
                reactance_ohms=draw(
                    st.floats(-500, 500, allow_nan=False, allow_infinity=False)
                ),
            )
        )

    # Optional radiation patterns
    has_rp = draw(st.booleans())
    radiation_patterns = {}
    if has_rp:
        num_pattern_freqs = draw(st.integers(1, min(n_freqs, 3)))
        for f in freqs[:num_pattern_freqs]:
            n_points = draw(st.integers(1, 5))
            points = [
                RadiationPatternPoint(
                    azimuth_deg=draw(
                        st.floats(0, 360, allow_nan=False, allow_infinity=False)
                    ),
                    elevation_deg=draw(
                        st.floats(0, 180, allow_nan=False, allow_infinity=False)
                    ),
                    gain_dbi=draw(
                        st.floats(-30, 30, allow_nan=False, allow_infinity=False)
                    ),
                )
                for _ in range(n_points)
            ]
            max_gain = max(p.gain_dbi for p in points)
            max_point = next(p for p in points if p.gain_dbi == max_gain)
            ftb = draw(
                st.one_of(
                    st.none(),
                    st.floats(0, 50, allow_nan=False, allow_infinity=False),
                )
            )
            radiation_patterns[f] = RadiationPatternData(
                points=points,
                max_gain_dbi=max_gain,
                max_gain_azimuth_deg=max_point.azimuth_deg,
                max_gain_elevation_deg=max_point.elevation_deg,
                front_to_back_ratio_db=ftb,
            )

    return SimulationResults(
        frequencies_mhz=freqs,
        impedance_data=impedance_data,
        has_radiation_pattern=has_rp,
        radiation_patterns=radiation_patterns,
    )


@st.composite
def valid_native_metadata(draw):
    """Generate valid NativeMetadataInput."""
    name = draw(
        st.text(
            min_size=1,
            max_size=200,
            alphabet=st.characters(whitelist_categories=("L", "N", "P", "Z")),
        )
    )
    desc = draw(
        st.text(
            min_size=1,
            max_size=200,
            alphabet=st.characters(whitelist_categories=("L", "N", "P", "Z")),
        )
    )
    n_tags = draw(st.integers(1, 5))
    tags = [
        draw(
            st.text(
                min_size=1,
                max_size=50,
                alphabet=st.characters(whitelist_categories=("L", "N")),
            )
        )
        for _ in range(n_tags)
    ]
    return NativeMetadataInput(name=name, description=desc, tags=tags)


# =============================================================================
# Property Test
# =============================================================================


@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
@given(data=st.data())
def test_native_round_trip_preserves_all_data(data):
    """Property 1: serialize → deserialize preserves all model data exactly."""
    model_input = data.draw(valid_model_input())
    metadata = data.draw(valid_native_metadata())
    sim_results = data.draw(
        st.one_of(st.none(), valid_simulation_results(model_input))
    )

    # Serialize
    json_str = serialize_native(model_input, metadata, sim_results)

    # Deserialize
    doc = deserialize_native(json_str)

    # --- Verify model wires are exactly equal ---
    assert len(doc.model_input.wires) == len(model_input.wires)
    for orig, rt in zip(model_input.wires, doc.model_input.wires):
        assert rt.x1 == orig.x1
        assert rt.y1 == orig.y1
        assert rt.z1 == orig.z1
        assert rt.x2 == orig.x2
        assert rt.y2 == orig.y2
        assert rt.z2 == orig.z2
        assert rt.segments == orig.segments
        assert rt.radius == orig.radius

    # --- Verify sources are exactly equal ---
    assert len(doc.model_input.sources) == len(model_input.sources)
    for orig, rt in zip(model_input.sources, doc.model_input.sources):
        assert rt.wire_index == orig.wire_index
        assert rt.segment_index == orig.segment_index
        assert rt.voltage_real == orig.voltage_real
        assert rt.voltage_imag == orig.voltage_imag

    # --- Verify loads ---
    if model_input.loads is None:
        assert doc.model_input.loads is None
    else:
        assert doc.model_input.loads is not None
        assert len(doc.model_input.loads) == len(model_input.loads)
        for orig, rt in zip(model_input.loads, doc.model_input.loads):
            assert rt.wire_index == orig.wire_index
            assert rt.segment_index == orig.segment_index
            assert rt.resistance == orig.resistance
            assert rt.inductance == orig.inductance
            assert rt.capacitance == orig.capacitance

    # --- Verify ground ---
    if model_input.ground is None:
        assert doc.model_input.ground is None
    else:
        assert doc.model_input.ground is not None
        assert doc.model_input.ground.type == model_input.ground.type
        assert doc.model_input.ground.conductivity == model_input.ground.conductivity
        assert (
            doc.model_input.ground.dielectric_constant
            == model_input.ground.dielectric_constant
        )

    # --- Verify metadata ---
    assert doc.metadata["name"] == metadata.name
    assert doc.metadata["description"] == metadata.description
    assert doc.metadata["tags"] == list(metadata.tags)

    # --- Verify simulation results ---
    if sim_results is None:
        assert doc.simulation is None
    else:
        assert doc.simulation is not None
        assert doc.simulation.frequencies_mhz == sim_results.frequencies_mhz

        # Verify impedance data
        assert len(doc.simulation.impedance_data) == len(sim_results.impedance_data)
        for orig, rt in zip(sim_results.impedance_data, doc.simulation.impedance_data):
            assert rt.frequency_mhz == orig.frequency_mhz
            assert rt.resistance_ohms == orig.resistance_ohms
            assert rt.reactance_ohms == orig.reactance_ohms

        # Verify radiation patterns
        assert doc.simulation.has_radiation_pattern == sim_results.has_radiation_pattern
        assert len(doc.simulation.radiation_patterns) == len(
            sim_results.radiation_patterns
        )
        for freq_key, orig_pattern in sim_results.radiation_patterns.items():
            # The serializer uses str(freq) as key, deserializer converts back to float
            assert freq_key in doc.simulation.radiation_patterns
            rt_pattern = doc.simulation.radiation_patterns[freq_key]

            assert rt_pattern.max_gain_dbi == orig_pattern.max_gain_dbi
            assert rt_pattern.max_gain_azimuth_deg == orig_pattern.max_gain_azimuth_deg
            assert (
                rt_pattern.max_gain_elevation_deg
                == orig_pattern.max_gain_elevation_deg
            )
            assert (
                rt_pattern.front_to_back_ratio_db
                == orig_pattern.front_to_back_ratio_db
            )

            assert len(rt_pattern.points) == len(orig_pattern.points)
            for orig_pt, rt_pt in zip(orig_pattern.points, rt_pattern.points):
                assert rt_pt.azimuth_deg == orig_pt.azimuth_deg
                assert rt_pt.elevation_deg == orig_pt.elevation_deg
                assert rt_pt.gain_dbi == orig_pt.gain_dbi
