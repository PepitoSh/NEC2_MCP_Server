"""Unit tests for save_model and load_model functions in model_manager.py.

Tests cover:
- save_model native with/without metadata
- save_model nec with/without comments
- save_model with no model errors
- load_model native with malformed JSON (error, state preserved)
- load_model nec with empty content (error, state preserved)
- load_model nec with invalid geometry (error, state preserved)
"""

import json

import pytest

from nec2_mcp_server.model_manager import save_model, load_model
from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    LoadModelInput,
    ModelMetadata,
    NativeMetadataInput,
    SaveModelInput,
    WireDefinition,
)
from nec2_mcp_server.state import ServerState


# =============================================================================
# Helpers
# =============================================================================


def _make_dipole_input() -> CreateAntennaModelInput:
    """Create a simple dipole model input for testing."""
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


def _state_with_model() -> ServerState:
    """Create a ServerState that has a model loaded (mock context)."""
    state = ServerState()
    state.context = object()  # Mock PyNEC context
    state.model_metadata = ModelMetadata(
        wire_count=1,
        source_count=1,
        load_count=0,
        ground_type="free_space",
        total_segments=11,
    )
    state.model_input = _make_dipole_input()
    return state


# =============================================================================
# Tests: save_model
# =============================================================================


class TestSaveModelNative:
    """Tests for save_model with format='native'."""

    def test_save_native_with_explicit_metadata(self):
        """save_model native with explicit metadata produces valid JSON."""
        state = _state_with_model()
        metadata = NativeMetadataInput(
            name="Test Dipole",
            description="A test dipole antenna",
            tags=["dipole", "test"],
        )
        inp = SaveModelInput(format="native", metadata=metadata)

        result = save_model(inp, state)

        assert result["success"] is True
        content = result["data"]["content"]
        # Should be valid JSON
        doc = json.loads(content)
        assert doc["schema_version"] == "1.0"
        assert doc["metadata"]["name"] == "Test Dipole"
        assert doc["metadata"]["description"] == "A test dipole antenna"
        assert doc["metadata"]["tags"] == ["dipole", "test"]
        assert doc["model"]["wires"] is not None
        assert len(doc["model"]["wires"]) == 1

    def test_save_native_stores_metadata_in_state(self):
        """save_model native stores metadata in state for future saves."""
        state = _state_with_model()
        metadata = NativeMetadataInput(
            name="Stored Name",
            description="Stored Description",
            tags=["stored"],
        )
        inp = SaveModelInput(format="native", metadata=metadata)

        save_model(inp, state)

        assert state.native_metadata == {
            "name": "Stored Name",
            "description": "Stored Description",
            "tags": ["stored"],
        }

    def test_save_native_without_explicit_metadata_uses_state(self):
        """save_model native without explicit metadata uses state.native_metadata."""
        state = _state_with_model()
        state.native_metadata = {
            "name": "From State",
            "description": "State description",
            "tags": ["state-tag"],
        }
        inp = SaveModelInput(format="native", metadata=None)

        result = save_model(inp, state)

        assert result["success"] is True
        doc = json.loads(result["data"]["content"])
        assert doc["metadata"]["name"] == "From State"
        assert doc["metadata"]["description"] == "State description"
        assert doc["metadata"]["tags"] == ["state-tag"]

    def test_save_native_no_metadata_no_state_metadata_error(self):
        """save_model native without any metadata returns error."""
        state = _state_with_model()
        state.native_metadata = None
        inp = SaveModelInput(format="native", metadata=None)

        result = save_model(inp, state)

        assert result["success"] is False
        assert "Metadata required" in result["error"]


class TestSaveModelNec:
    """Tests for save_model with format='nec'."""

    def test_save_nec_with_comments(self):
        """save_model nec with comments includes CM cards in output."""
        state = _state_with_model()
        inp = SaveModelInput(
            format="nec",
            comments=["Designed by test", "2m band dipole"],
        )

        result = save_model(inp, state)

        assert result["success"] is True
        content = result["data"]["content"]
        assert "CM" in content
        assert "Designed by test" in content
        assert "2m band dipole" in content
        assert "CE" in content

    def test_save_nec_without_comments(self):
        """save_model nec without comments produces no CM cards."""
        state = _state_with_model()
        inp = SaveModelInput(format="nec", comments=None)

        result = save_model(inp, state)

        assert result["success"] is True
        content = result["data"]["content"]
        assert "CM" not in content
        # Should still have GW card for the wire
        assert "GW" in content


class TestSaveModelErrors:
    """Tests for save_model error conditions."""

    def test_save_with_no_model_returns_error(self):
        """save_model with empty state returns 'No antenna model exists'."""
        state = ServerState()  # Empty, no model
        inp = SaveModelInput(format="nec")

        result = save_model(inp, state)

        assert result["success"] is False
        assert "No antenna model exists" in result["error"]


# =============================================================================
# Tests: load_model
# =============================================================================


class TestLoadModelNativeErrors:
    """Tests for load_model native format error paths (no PyNEC needed)."""

    def test_load_native_malformed_json_error_state_preserved(self):
        """load_model native with malformed JSON returns error, state unchanged."""
        state = _state_with_model()
        original_context = state.context
        original_metadata = state.model_metadata
        original_input = state.model_input

        inp = LoadModelInput(format="native", content="not valid json {{{")

        result = load_model(inp, state)

        assert result["success"] is False
        assert "JSON parsing error" in result["error"]
        # State should be preserved
        assert state.context is original_context
        assert state.model_metadata is original_metadata
        assert state.model_input is original_input

    def test_load_native_invalid_schema_version_error(self):
        """load_model native with wrong schema version returns error."""
        state = _state_with_model()
        original_context = state.context

        content = json.dumps({
            "schema_version": "99.0",
            "metadata": {"name": "X", "description": "Y", "tags": ["z"]},
            "model": {},
        })
        inp = LoadModelInput(format="native", content=content)

        result = load_model(inp, state)

        assert result["success"] is False
        # State preserved
        assert state.context is original_context

    def test_load_native_invalid_model_data_error(self):
        """load_model native with invalid model data returns error, state preserved."""
        state = _state_with_model()
        original_context = state.context

        # Valid JSON, correct schema, but invalid model (no wires/sources)
        content = json.dumps({
            "schema_version": "1.0",
            "metadata": {"name": "X", "description": "Y", "tags": ["z"]},
            "model": {"wires": [], "sources": []},
        })
        inp = LoadModelInput(format="native", content=content)

        result = load_model(inp, state)

        assert result["success"] is False
        # State preserved
        assert state.context is original_context


class TestLoadModelNecErrors:
    """Tests for load_model NEC format error paths (no PyNEC needed)."""

    def test_load_nec_empty_content_error_state_preserved(self):
        """load_model nec with empty content returns error, state unchanged."""
        state = _state_with_model()
        original_context = state.context
        original_metadata = state.model_metadata

        inp = LoadModelInput(format="nec", content="")

        result = load_model(inp, state)

        assert result["success"] is False
        # State should be preserved
        assert state.context is original_context
        assert state.model_metadata is original_metadata

    def test_load_nec_invalid_geometry_error_state_preserved(self):
        """load_model nec with invalid geometry returns error, state unchanged."""
        state = _state_with_model()
        original_context = state.context
        original_metadata = state.model_metadata

        # GW card with zero-length wire (start == end) should fail validation
        nec_content = (
            "GW    1   11 0.00000E+00 0.00000E+00 0.00000E+00"
            " 0.00000E+00 0.00000E+00 0.00000E+00 1.00000E-03\n"
            "GE    0\n"
            "EX    0    1    6    0 1.00000E+00 0.00000E+00\n"
            "EN\n"
        )
        inp = LoadModelInput(format="nec", content=nec_content)

        result = load_model(inp, state)

        assert result["success"] is False
        # State should be preserved
        assert state.context is original_context
        assert state.model_metadata is original_metadata

    def test_load_nec_no_wires_error_state_preserved(self):
        """load_model nec with no GW cards returns error, state unchanged."""
        state = _state_with_model()
        original_context = state.context

        # NEC deck with no geometry, just termination
        nec_content = "GE    0\nEN\n"
        inp = LoadModelInput(format="nec", content=nec_content)

        result = load_model(inp, state)

        assert result["success"] is False
        # State should be preserved
        assert state.context is original_context
