# Feature: nec-file-load-save, Property 8: Load Failure Preserves Existing State
"""Property-based test: load_model with invalid content preserves existing state.

For any existing server state (with a loaded model and optional simulation results),
when load_model is called with invalid content (malformed JSON, invalid schema, or
invalid NEC card deck), the server SHALL preserve the existing model, simulation
results, and metadata unchanged after the failed operation.

Validates: Requirements 2.7, 2.8, 8.6
"""

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.model_manager import load_model
from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    ImpedancePoint,
    LoadModelInput,
    ModelMetadata,
    SimulationResults,
    WireDefinition,
)
from nec2_mcp_server.state import ServerState


# =============================================================================
# Helpers
# =============================================================================


def _make_dipole_input() -> CreateAntennaModelInput:
    """Create a simple dipole model input for pre-existing state."""
    return CreateAntennaModelInput(
        wires=[
            WireDefinition(
                x1=0.0, y1=0.0, z1=-0.5,
                x2=0.0, y2=0.0, z2=0.5,
                segments=11,
                radius=0.001,
            )
        ],
        sources=[
            ExcitationSource(
                wire_index=0,
                segment_index=6,
                voltage_real=1.0,
                voltage_imag=0.0,
            )
        ],
    )


def _make_simulation_results() -> SimulationResults:
    """Create mock simulation results for pre-existing state."""
    return SimulationResults(
        frequencies_mhz=[146.0],
        impedance_data=[
            ImpedancePoint(
                frequency_mhz=146.0,
                resistance_ohms=72.5,
                reactance_ohms=-1.2,
            )
        ],
        has_radiation_pattern=False,
        radiation_patterns={},
    )


def _make_populated_state() -> ServerState:
    """Create a ServerState with pre-existing model, results, and metadata."""
    state = ServerState()
    # Use a sentinel object for context so we can verify identity
    state.context = object()
    state.model_input = _make_dipole_input()
    state.model_metadata = ModelMetadata(
        wire_count=1,
        source_count=1,
        load_count=0,
        ground_type="free_space",
        total_segments=11,
    )
    state.simulation_results = _make_simulation_results()
    state.native_metadata = {"name": "Existing Model", "description": "A test model", "tags": ["test"]}
    state.rp_call_count = 3
    state.comments = ["original comment"]
    return state


# =============================================================================
# Strategies
# =============================================================================


@st.composite
def invalid_content_for_format(draw):
    """Generate content that will fail parsing for either format.

    For native format: generates malformed JSON or structurally invalid documents.
    For NEC format: generates content that fails NEC parsing validation.
    """
    fmt = draw(st.sampled_from(["native", "nec"]))

    if fmt == "native":
        # Invalid JSON or wrong schema — all should trigger parse/validation errors
        content = draw(st.sampled_from([
            "not json at all",
            '{"schema_version": "99.0"}',
            '{"schema_version": "1.0", "model": {"wires": [], "sources": []}}',
            "{malformed",
            "",
            "null",
            "[]",
            '{"schema_version": "1.0", "metadata": {}, "model": null}',
            '{"no_schema": true}',
            "{{{{",
        ]))
    else:
        # Invalid NEC content — all should trigger parsing errors
        content = draw(st.sampled_from([
            "",  # empty — no geometry
            "GW,1,0,0,0,-0.5,0,0,0.5,0.001\nEX,0,1,6,0,1,0\nEN",  # segments=0
            "EX,0,1,6,0,1,0\nEN",  # no geometry cards
            "GW,1,11,0,0,-0.5,0,0,0.5,0.001\nEN",  # no excitation
            "GW,1,11,0,0,0,0,0,0,0.001\nEX,0,1,6,0,1,0\nEN",  # zero-length wire
            "GW,1,11,0,0,-0.5,0,0,0.5,-0.001\nEX,0,1,6,0,1,0\nEN",  # negative radius
            "GW,1,11,0,0,-0.5,0,0,0.5,0.001\nEX,0,99,6,0,1,0\nEN",  # bad EX tag ref
            "GW,1,2001,0,0,-0.5,0,0,0.5,0.001\nEX,0,1,6,0,1,0\nEN",  # segments > 2000
        ]))

    return fmt, content


# =============================================================================
# Property Test
# =============================================================================


@settings(max_examples=100)
@given(data=st.data())
def test_load_failure_preserves_state(data):
    """Property: load_model with invalid content preserves all state fields.

    Given pre-existing state with model_input, simulation_results,
    native_metadata, and model_metadata, a failed load_model call must
    leave all of these fields unchanged.

    **Validates: Requirements 2.7, 2.8, 8.6**
    """
    fmt, content = data.draw(invalid_content_for_format())

    # Set up state with pre-existing model
    state = _make_populated_state()

    # Capture original state references/values for comparison
    original_context = state.context
    original_model_input = state.model_input
    original_model_metadata = state.model_metadata
    original_simulation_results = state.simulation_results
    original_native_metadata = state.native_metadata
    original_rp_call_count = state.rp_call_count
    original_comments = state.comments

    # Attempt load (should fail)
    validated = LoadModelInput(format=fmt, content=content)
    result = load_model(validated, state)

    # Verify failure
    assert result["success"] is False, (
        f"Expected load_model to fail for format={fmt!r} "
        f"with content={content!r}, but got success"
    )

    # Verify state unchanged — identity checks where possible
    assert state.context is original_context, (
        "state.context was modified after failed load"
    )
    assert state.model_input is original_model_input, (
        "state.model_input was modified after failed load"
    )
    assert state.model_metadata is original_model_metadata, (
        "state.model_metadata was modified after failed load"
    )
    assert state.simulation_results is original_simulation_results, (
        "state.simulation_results was modified after failed load"
    )
    assert state.native_metadata == original_native_metadata, (
        "state.native_metadata was modified after failed load"
    )
    assert state.rp_call_count == original_rp_call_count, (
        "state.rp_call_count was modified after failed load"
    )
    assert state.comments == original_comments, (
        "state.comments was modified after failed load"
    )
