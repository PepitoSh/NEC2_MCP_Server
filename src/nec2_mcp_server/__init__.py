"""NEC2 MCP Server - An MCP server wrapping NEC2 for antenna simulation."""

from .api import Simulator
from .exceptions import ModelError, NEC2Error, SimulationError, ValidationError

__all__ = ["Simulator", "NEC2Error", "ValidationError", "ModelError", "SimulationError"]
