# Feature: nec-file-load-save, Property 3: Native Serialization Schema Conformance
"""Property-based test: serialize_native produces JSON with correct structure
(schema_version, metadata, model, simulation fields) matching input.

Validates: Requirements 1.1, 1.2, 1.4, 1.5, 1.6
"""

import json
import math

import hypothesis.strategies as st
from hypothesis import assume, given, settings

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
from nec2_mcp_server.native_serializer import serialize_native


# =============================================================================
# Hypothesis Strategies (reused from test_pbt_native_roundtrip.py)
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


@settings(max_examples=100)
@given(data=st.data())
def test_native_schema_conformance(data):
    """Property 3: serialize_native produces JSON with correct structure matching input.

    **Validates: Requirements 1.1, 1.2, 1.4, 1.5, 1.6**
    """
    model_input = data.draw(valid_model_input())
    metadata = data.draw(valid_native_metadata())
    sim_results = data.draw(
        st.one_of(st.none(), valid_simulation_results(model_input))
    )

    json_str = serialize_native(model_input, metadata, sim_results)
    doc = json.loads(json_str)

    # --- schema_version ---
    assert doc["schema_version"] == "1.0"

    # --- metadata structure ---
    assert isinstance(doc["metadata"], dict)
    assert doc["metadata"]["name"] == metadata.name
    assert doc["metadata"]["description"] == metadata.description
    assert doc["metadata"]["tags"] == list(metadata.tags)

    # --- model structure ---
    assert isinstance(doc["model"], dict)
    assert len(doc["model"]["wires"]) == len(model_input.wires)
    for wire_doc, wire_input in zip(doc["model"]["wires"], model_input.wires):
        assert "x1" in wire_doc
        assert "y1" in wire_doc
        assert "z1" in wire_doc
        assert "x2" in wire_doc
        assert "y2" in wire_doc
        assert "z2" in wire_doc
        assert "segments" in wire_doc
        assert "radius" in wire_doc

    assert len(doc["model"]["sources"]) == len(model_input.sources)

    if model_input.loads is None:
        assert doc["model"]["loads"] is None
    else:
        assert len(doc["model"]["loads"]) == len(model_input.loads)

    if model_input.ground is None:
        assert doc["model"]["ground"] is None
    else:
        assert isinstance(doc["model"]["ground"], dict)
        assert doc["model"]["ground"]["type"] == model_input.ground.type

    # --- simulation structure ---
    if sim_results is None:
        assert doc["simulation"] is None
    else:
        assert isinstance(doc["simulation"], dict)
        assert "frequencies_mhz" in doc["simulation"]
        assert "impedance" in doc["simulation"]
        assert "radiation_patterns" in doc["simulation"]
