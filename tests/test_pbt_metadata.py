# Feature: nec-file-load-save, Property 4: Metadata Validation and Auto-Fill
"""Property-based tests:
(a) Invalid metadata causes ValidationError on NativeMetadataInput.
(b) State with stored metadata allows save_model without explicit metadata.

Validates: Requirements 1.3, 1.8, 2.6, 8.8
"""

import math
from unittest.mock import MagicMock

import hypothesis.strategies as st
from hypothesis import assume, given, settings
from pydantic import ValidationError

from nec2_mcp_server.model_manager import save_model
from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    ModelMetadata,
    NativeMetadataInput,
    SaveModelInput,
    WireDefinition,
)
from nec2_mcp_server.state import ServerState


# =============================================================================
# Hypothesis Strategies
# =============================================================================

# Printable alphabet for text generation (avoid control chars that might trip validators)
_PRINTABLE = st.characters(
    whitelist_categories=("L", "N", "P", "S", "Z"),
    blacklist_characters="\x00",
)


@st.composite
def invalid_native_metadata(draw):
    """Generate metadata that fails validation in at least one way."""
    invalid_field = draw(
        st.sampled_from(
            [
                "name_empty",
                "name_long",
                "desc_empty",
                "desc_long",
                "tags_empty",
                "tags_too_many",
                "tag_empty",
                "tag_long",
            ]
        )
    )

    if invalid_field == "name_empty":
        return {"name": "", "description": "valid desc", "tags": ["valid"]}
    elif invalid_field == "name_long":
        return {"name": "x" * 201, "description": "valid desc", "tags": ["valid"]}
    elif invalid_field == "desc_empty":
        return {"name": "valid name", "description": "", "tags": ["valid"]}
    elif invalid_field == "desc_long":
        return {"name": "valid name", "description": "x" * 2001, "tags": ["valid"]}
    elif invalid_field == "tags_empty":
        return {"name": "valid name", "description": "valid desc", "tags": []}
    elif invalid_field == "tags_too_many":
        return {"name": "valid name", "description": "valid desc", "tags": ["t"] * 21}
    elif invalid_field == "tag_empty":
        return {"name": "valid name", "description": "valid desc", "tags": [""]}
    else:  # tag_long
        return {"name": "valid name", "description": "valid desc", "tags": ["x" * 51]}


@st.composite
def valid_stored_metadata(draw):
    """Generate valid metadata dict suitable for state.native_metadata."""
    name = draw(st.text(min_size=1, max_size=200, alphabet=_PRINTABLE))
    desc = draw(st.text(min_size=1, max_size=200, alphabet=_PRINTABLE))
    num_tags = draw(st.integers(min_value=1, max_value=5))
    tags = [
        draw(st.text(min_size=1, max_size=50, alphabet=_PRINTABLE))
        for _ in range(num_tags)
    ]
    return {"name": name, "description": desc, "tags": tags}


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
    """Generate a valid CreateAntennaModelInput (simple dipole-like)."""
    wire = draw(valid_wire())
    seg_idx = draw(st.integers(1, wire.segments))
    return CreateAntennaModelInput(
        wires=[wire],
        sources=[
            ExcitationSource(
                wire_index=0,
                segment_index=seg_idx,
                voltage_real=1.0,
                voltage_imag=0.0,
            )
        ],
    )


# =============================================================================
# Property 4a: Invalid metadata causes ValidationError
# =============================================================================


@settings(max_examples=100)
@given(invalid_meta=invalid_native_metadata())
def test_invalid_metadata_causes_validation_error(invalid_meta):
    """Any metadata violating constraints (name empty or >200, description empty
    or >2000, tags empty or >20, tag items empty or >50 chars) must raise
    ValidationError when constructing NativeMetadataInput.
    """
    raised = False
    try:
        NativeMetadataInput(**invalid_meta)
    except ValidationError:
        raised = True

    assert raised, (
        f"Expected ValidationError for invalid metadata {invalid_meta}, but none raised"
    )


# =============================================================================
# Property 4b: State with stored metadata allows save_model without explicit metadata
# =============================================================================


@settings(max_examples=100)
@given(
    stored_meta=valid_stored_metadata(),
    model_input=valid_model_input(),
)
def test_state_with_stored_metadata_allows_save_without_explicit(
    stored_meta, model_input
):
    """When state has stored native_metadata (from a previous load/save),
    calling save_model with format='native' and metadata=None should succeed
    using the stored metadata.
    """
    # Set up state with model and stored metadata
    state = ServerState()
    # Use a mock for the PyNEC context (we don't need real simulation)
    mock_context = MagicMock()
    metadata = ModelMetadata(
        wire_count=len(model_input.wires),
        source_count=len(model_input.sources),
        load_count=0,
        ground_type="free_space",
        total_segments=sum(w.segments for w in model_input.wires),
    )
    state.replace_model(mock_context, metadata, model_input)
    state.native_metadata = stored_meta

    # Call save_model without explicit metadata
    validated_input = SaveModelInput(format="native", metadata=None)
    result = save_model(validated_input, state)

    # Verify success
    assert result["success"] is True, (
        f"Expected success but got: {result.get('error', 'unknown error')}"
    )
    assert "content" in result.get("data", {}), "Expected content in response data"
