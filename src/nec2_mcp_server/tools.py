"""Tool handler functions for the NEC2 MCP Server.

Each handler:
1. Accepts keyword arguments from the FastMCP framework
2. Validates input using Pydantic models (catching ValidationError)
3. Delegates to model_manager functions
4. Returns the response dict (already formatted by model_manager)

A module-level ServerState instance is shared across all handlers.
It is initialized here and can be accessed/replaced by server.py during setup.
"""

from __future__ import annotations

from pydantic import ValidationError

from . import model_manager
from .models import (
    CreateAntennaModelInput,
    FrequencySpec,
    GetImpedanceInput,
    GetRadiationPatternInput,
    LoadModelInput,
    SaveModelInput,
)
from .response import error_response
from .state import ServerState

# Module-level state — set by server.py during initialization
_state: ServerState = ServerState()


def get_state() -> ServerState:
    """Return the module-level server state instance."""
    return _state


def set_state(state: ServerState) -> None:
    """Replace the module-level server state instance.

    Used by server.py during initialization to inject a shared state.
    """
    global _state
    _state = state


# =============================================================================
# Tool Handlers
# =============================================================================


def create_antenna_model(**kwargs) -> dict:
    """Handle the create_antenna_model tool call.

    Validates input against CreateAntennaModelInput, then delegates to
    model_manager.create_model to build the PyNEC context and store it.

    Returns:
        A response dict with success/error envelope.
    """
    try:
        validated_input = CreateAntennaModelInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    try:
        return model_manager.create_model(validated_input, _state)
    except Exception as e:
        return error_response(f"NEC2 solver error: {str(e)}")


def run_simulation(**kwargs) -> dict:
    """Handle the run_simulation tool call.

    Checks that an antenna model exists, validates the frequency specification,
    then delegates to model_manager.run_simulation.

    Returns:
        A response dict with success/error envelope.
    """
    if not _state.has_model():
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    try:
        freq_spec = FrequencySpec(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    try:
        return model_manager.run_simulation(freq_spec, _state)
    except Exception as e:
        return error_response(f"NEC2 solver error: {str(e)}")


def get_radiation_pattern(**kwargs) -> dict:
    """Handle the get_radiation_pattern tool call.

    Checks that simulation results exist, validates the angular range input,
    then delegates to model_manager.get_radiation_pattern.

    Returns:
        A response dict with success/error envelope.
    """
    if not _state.has_results():
        return error_response(
            "No simulation results available. Call run_simulation first."
        )

    try:
        validated_input = GetRadiationPatternInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    try:
        return model_manager.get_radiation_pattern(validated_input, _state)
    except Exception as e:
        return error_response(f"NEC2 solver error: {str(e)}")


def get_impedance(**kwargs) -> dict:
    """Handle the get_impedance tool call.

    Checks that simulation results exist, validates the reference impedance input,
    then delegates to model_manager.get_impedance.

    Returns:
        A response dict with success/error envelope.
    """
    if not _state.has_results():
        return error_response(
            "No simulation results available. Call run_simulation first."
        )

    try:
        validated_input = GetImpedanceInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    try:
        return model_manager.get_impedance(validated_input, _state)
    except Exception as e:
        return error_response(f"NEC2 solver error: {str(e)}")


def save_model(**kwargs) -> dict:
    """Handle the save_model tool call.

    Checks that an antenna model exists, validates input against SaveModelInput,
    then delegates to model_manager.save_model.

    Returns:
        A response dict with success/error envelope.
    """
    if not _state.has_model():
        return error_response("No antenna model exists. Call create_antenna_model first.")

    try:
        validated_input = SaveModelInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    try:
        return model_manager.save_model(validated_input, _state)
    except Exception as e:
        return error_response(f"Save error: {str(e)}")


def load_model(**kwargs) -> dict:
    """Handle the load_model tool call.

    Pre-checks content size before Pydantic parsing for efficiency,
    validates input against LoadModelInput, then delegates to
    model_manager.load_model.

    Returns:
        A response dict with success/error envelope.
    """
    # Pre-check content size before Pydantic parsing for efficiency
    content = kwargs.get("content", "")
    format_val = kwargs.get("format", "")
    max_size = 5_000_000 if format_val == "native" else 1_000_000
    if len(content) > max_size:
        return error_response("Content exceeds maximum size")

    try:
        validated_input = LoadModelInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    try:
        return model_manager.load_model(validated_input, _state)
    except Exception as e:
        return error_response(f"Load error: {str(e)}")
