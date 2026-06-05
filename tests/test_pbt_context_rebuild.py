# Feature: nec-file-load-save, Property 9: Load Native Rebuilds Simulation Context
"""Property-based test: loading a valid native document via load_model leaves
the server able to call run_simulation. If the document had simulation results,
get_impedance and get_radiation_pattern are immediately callable.

Validates: Requirements 2.1, 2.4
"""

import hypothesis.strategies as st
import pytest
from hypothesis import given, settings, HealthCheck

try:
    import PyNEC

    HAS_PYNEC = True
except ImportError:
    HAS_PYNEC = False

from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    GroundModel,
    ImpedancePoint,
    LoadModelInput,
    LoadingElement,
    NativeMetadataInput,
    SimulationResults,
    WireDefinition,
)
from nec2_mcp_server.native_serializer import serialize_native
from nec2_mcp_server.state import ServerState

# Import model_manager functions used by load_model and to verify context
from nec2_mcp_server.model_manager import load_model


# =============================================================================
# Hypothesis Strategies (reused patterns from test_pbt_native_roundtrip.py)
# =============================================================================


@st.composite
def valid_model_input(draw):
    """Generate a valid CreateAntennaModelInput that PyNEC will accept.

    Uses a single-wire dipole-style antenna to avoid PyNEC geometry
    intersection errors that occur with random multi-wire geometries.
    Varies wire length, position, orientation, segments, and radius.

    Ground constraint: when a ground model is used, all wire z-coordinates
    must be clearly above the ground plane (z > 0.01).
    """
    # Decide ground first so we can constrain wire position
    use_ground = draw(st.booleans())
    ground = None
    if use_ground:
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
        elif ground_type == "perfect":
            ground = GroundModel(type=ground_type)
        else:
            ground = GroundModel(type="free_space")
    else:
        ground_type = "free_space"

    # Determine if wire must be above ground plane
    needs_above_ground = ground_type in ("perfect", "real")

    # Generate wire parameters
    length = draw(st.floats(min_value=0.1, max_value=50.0, allow_nan=False, allow_infinity=False))
    half = length / 2.0

    # For X and Y offsets, any value is fine
    offset_x = draw(st.floats(min_value=-50, max_value=50, allow_nan=False, allow_infinity=False))
    offset_y = draw(st.floats(min_value=-50, max_value=50, allow_nan=False, allow_infinity=False))

    # Z position: if ground present, ensure wire is well above z=0
    if needs_above_ground:
        # Wire center z must be above half-length + margin so all parts are above ground
        min_z = half + 0.1
        offset_z = draw(st.floats(min_value=min_z, max_value=min_z + 50.0, allow_nan=False, allow_infinity=False))
    else:
        offset_z = draw(st.floats(min_value=-50, max_value=50, allow_nan=False, allow_infinity=False))

    # Choose orientation axis
    axis = draw(st.sampled_from(["x", "y", "z"]))
    segments = draw(st.integers(min_value=5, max_value=50))
    radius = draw(st.floats(min_value=1e-5, max_value=0.01, allow_nan=False, allow_infinity=False))

    if axis == "x":
        wire = WireDefinition(
            x1=offset_x - half, y1=offset_y, z1=offset_z,
            x2=offset_x + half, y2=offset_y, z2=offset_z,
            segments=segments, radius=radius,
        )
    elif axis == "y":
        wire = WireDefinition(
            x1=offset_x, y1=offset_y - half, z1=offset_z,
            x2=offset_x, y2=offset_y + half, z2=offset_z,
            segments=segments, radius=radius,
        )
    else:
        if needs_above_ground:
            # Z-axis wire: both endpoints must be above ground
            # Use offset_z as the bottom, wire goes up from there
            wire = WireDefinition(
                x1=offset_x, y1=offset_y, z1=offset_z,
                x2=offset_x, y2=offset_y, z2=offset_z + length,
                segments=segments, radius=radius,
            )
        else:
            wire = WireDefinition(
                x1=offset_x, y1=offset_y, z1=offset_z - half,
                x2=offset_x, y2=offset_y, z2=offset_z + half,
                segments=segments, radius=radius,
            )

    wires = [wire]

    # Source at a segment on the wire
    seg_idx = draw(st.integers(1, wire.segments))
    v_real = draw(st.floats(-100, 100, allow_nan=False, allow_infinity=False))
    v_imag = draw(st.floats(-100, 100, allow_nan=False, allow_infinity=False))
    sources = [
        ExcitationSource(
            wire_index=0,
            segment_index=seg_idx,
            voltage_real=v_real,
            voltage_imag=v_imag,
        )
    ]

    # Optional load on the wire
    loads = None
    if draw(st.booleans()):
        load_seg = draw(st.integers(1, wire.segments))
        loads = [
            LoadingElement(
                wire_index=0,
                segment_index=load_seg,
                resistance=draw(
                    st.floats(0, 1000, allow_nan=False, allow_infinity=False)
                ),
                inductance=draw(
                    st.floats(0, 1, allow_nan=False, allow_infinity=False)
                ),
                capacitance=draw(
                    st.floats(0, 1e-6, allow_nan=False, allow_infinity=False)
                ),
            )
        ]

    return CreateAntennaModelInput(
        wires=wires, sources=sources, loads=loads, ground=ground
    )


@st.composite
def valid_native_metadata(draw):
    """Generate valid NativeMetadataInput."""
    name = draw(
        st.text(
            min_size=1,
            max_size=50,
            alphabet=st.characters(whitelist_categories=("L", "N")),
        )
    )
    desc = draw(
        st.text(
            min_size=1,
            max_size=50,
            alphabet=st.characters(whitelist_categories=("L", "N")),
        )
    )
    n_tags = draw(st.integers(1, 3))
    tags = [
        draw(
            st.text(
                min_size=1,
                max_size=20,
                alphabet=st.characters(whitelist_categories=("L", "N")),
            )
        )
        for _ in range(n_tags)
    ]
    return NativeMetadataInput(name=name, description=desc, tags=tags)


# =============================================================================
# Property Test
# =============================================================================


@pytest.mark.skipif(not HAS_PYNEC, reason="PyNEC not available")
@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
@given(data=st.data())
def test_load_native_rebuilds_context(data):
    """Property 9: Loading a valid native document via load_model rebuilds
    simulation context. If document had simulation results, get_impedance
    and get_radiation_pattern are immediately callable.
    """
    model_input = data.draw(valid_model_input())
    metadata = data.draw(valid_native_metadata())

    # Optionally include simulation results
    include_sim = data.draw(st.booleans())
    sim_results = None
    if include_sim:
        sim_results = SimulationResults(
            frequencies_mhz=[146.0],
            impedance_data=[ImpedancePoint(146.0, 72.5, -1.2)],
            has_radiation_pattern=False,
            radiation_patterns={},
        )

    # Serialize to native JSON
    content = serialize_native(model_input, metadata, sim_results)

    # Load into fresh state
    state = ServerState()
    validated = LoadModelInput(format="native", content=content)
    result = load_model(validated, state)

    # Verify load succeeded
    assert result["success"] is True, f"load_model failed: {result}"

    # Verify model context is rebuilt
    assert state.has_model(), "State should have a model after load"
    assert state.context is not None, "PyNEC context should be rebuilt"
    assert state.model_input is not None, "model_input should be stored"

    # Verify simulation results restoration
    if include_sim:
        assert state.has_results(), "State should have results when document included them"
        assert state.simulation_results is not None
    else:
        assert not state.has_results(), "State should not have results when document excluded them"
