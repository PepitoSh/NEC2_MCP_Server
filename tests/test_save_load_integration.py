"""Integration tests for save_model and load_model tool handlers.

Tests exercise the tools.save_model() and tools.load_model() handler functions
directly, verifying end-to-end behavior including tool registration, error handling,
and full create→save→load→verify workflows for both native and NEC formats.

Task 7.3: Integration tests for save/load tools
"""

import json

import pytest

from nec2_mcp_server import tools
from nec2_mcp_server.state import ServerState

# Check PyNEC availability for full workflow tests
try:
    import PyNEC

    HAS_PYNEC = True
except ImportError:
    HAS_PYNEC = False


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture(autouse=True)
def fresh_state():
    """Reset the tools module state before each test."""
    tools.set_state(ServerState())


def _dipole_kwargs():
    """Return kwargs for creating a simple half-wave dipole model."""
    return {
        "wires": [
            {
                "x1": 0.0,
                "y1": 0.0,
                "z1": -0.5,
                "x2": 0.0,
                "y2": 0.0,
                "z2": 0.5,
                "segments": 11,
                "radius": 0.001,
            }
        ],
        "sources": [
            {
                "wire_index": 0,
                "segment_index": 6,
                "voltage_real": 1.0,
                "voltage_imag": 0.0,
            }
        ],
    }


# =============================================================================
# Error tests: save_model with no model loaded
# =============================================================================


class TestSaveModelNoModel:
    """Tests that save_model errors when no model is loaded."""

    def test_save_nec_no_model(self):
        """save_model with format='nec' returns error when no model loaded."""
        result = tools.save_model(format="nec")
        assert result["success"] is False
        assert "No antenna model exists" in result["error"]

    def test_save_native_no_model(self):
        """save_model with format='native' returns error when no model loaded."""
        result = tools.save_model(format="native")
        assert result["success"] is False
        assert "No antenna model exists" in result["error"]


# =============================================================================
# Tests that need PyNEC for full workflow
# =============================================================================


@pytest.mark.skipif(not HAS_PYNEC, reason="PyNEC not available")
class TestSaveModelWithModel:
    """Tests that save_model succeeds after creating a model."""

    def test_save_native_succeeds(self):
        """save_model native succeeds with a loaded model and metadata."""
        # Create a model first
        create_result = tools.create_antenna_model(**_dipole_kwargs())
        assert create_result["success"] is True

        # Save as native
        result = tools.save_model(
            format="native",
            metadata={
                "name": "Test Dipole",
                "description": "A simple half-wave dipole for testing.",
                "tags": ["test", "dipole"],
            },
        )
        assert result["success"] is True
        content = result["data"]["content"]

        # Verify it's valid JSON with expected structure
        doc = json.loads(content)
        assert doc["schema_version"] == "1.0"
        assert doc["metadata"]["name"] == "Test Dipole"
        assert doc["metadata"]["tags"] == ["test", "dipole"]
        assert len(doc["model"]["wires"]) == 1
        assert len(doc["model"]["sources"]) == 1

    def test_save_nec_succeeds(self):
        """save_model nec succeeds with a loaded model."""
        # Create a model first
        create_result = tools.create_antenna_model(**_dipole_kwargs())
        assert create_result["success"] is True

        # Save as NEC
        result = tools.save_model(format="nec")
        assert result["success"] is True
        content = result["data"]["content"]

        # Verify NEC card deck structure
        assert "GW" in content
        assert "EX" in content
        assert "GE" in content
        assert "EN" in content


@pytest.mark.skipif(not HAS_PYNEC, reason="PyNEC not available")
class TestFullWorkflowNative:
    """Full workflow: create → save native → load native → verify."""

    def test_create_save_load_native(self):
        """Create a model, save as native, load from native, verify state."""
        # Step 1: Create a model
        create_result = tools.create_antenna_model(**_dipole_kwargs())
        assert create_result["success"] is True

        # Step 2: Save as native
        save_result = tools.save_model(
            format="native",
            metadata={
                "name": "Integration Dipole",
                "description": "Dipole for integration testing workflow.",
                "tags": ["integration", "test"],
            },
        )
        assert save_result["success"] is True
        saved_content = save_result["data"]["content"]

        # Step 3: Reset state and load from the saved content
        tools.set_state(ServerState())
        load_result = tools.load_model(format="native", content=saved_content)
        assert load_result["success"] is True

        # Step 4: Verify model is loaded in state
        state = tools.get_state()
        assert state.has_model()
        assert state.model_input is not None
        assert len(state.model_input.wires) == 1
        assert state.native_metadata is not None
        assert state.native_metadata["name"] == "Integration Dipole"


@pytest.mark.skipif(not HAS_PYNEC, reason="PyNEC not available")
class TestFullWorkflowNec:
    """Full workflow: create → save nec → load nec → verify."""

    def test_create_save_load_nec(self):
        """Create a model, save as NEC, load from NEC, verify state."""
        # Step 1: Create a model
        create_result = tools.create_antenna_model(**_dipole_kwargs())
        assert create_result["success"] is True

        # Step 2: Save as NEC
        save_result = tools.save_model(format="nec")
        assert save_result["success"] is True
        saved_content = save_result["data"]["content"]

        # Step 3: Reset state and load from the saved NEC content
        tools.set_state(ServerState())
        load_result = tools.load_model(format="nec", content=saved_content)
        assert load_result["success"] is True

        # Step 4: Verify model is loaded in state
        state = tools.get_state()
        assert state.has_model()
        assert state.model_input is not None
        assert len(state.model_input.wires) == 1


# =============================================================================
# Load error handling tests
# =============================================================================


class TestLoadModelErrors:
    """Tests that load_model returns errors for invalid content."""

    def test_load_native_invalid_json(self):
        """load_model native with non-JSON content returns error."""
        result = tools.load_model(format="native", content="not json")
        assert result["success"] is False
        assert "JSON parsing error" in result["error"] or "error" in result

    def test_load_nec_empty_content(self):
        """load_model nec with empty content returns error."""
        result = tools.load_model(format="nec", content="")
        assert result["success"] is False
        # Should indicate no valid geometry was found
        assert "error" in result
