"""Server state management for the NEC2 MCP Server.

Holds the current antenna model context, model metadata, and simulation results.
Enforces lifecycle rules: replacing a model clears previous simulation results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class ServerState:
    """Holds the single in-memory antenna model and associated simulation results.

    State transitions:
    - create_antenna_model -> sets context + model_metadata, clears simulation_results
    - run_simulation -> sets simulation_results
    - get_radiation_pattern / get_impedance -> reads simulation_results (error if None)

    While no model replacement occurs, existing simulation results are preserved.
    """

    context: Optional[Any] = field(default=None)
    """The PyNEC nec_context object for the current antenna model."""

    model_metadata: Optional[Any] = field(default=None)
    """ModelMetadata describing the current antenna model."""

    simulation_results: Optional[Any] = field(default=None)
    """SimulationResults from the most recent simulation run."""

    rp_call_count: int = field(default=0)
    """Tracks the number of rp_card calls made on the current context for index tracking."""

    def has_model(self) -> bool:
        """Return True if an antenna model is currently loaded."""
        return self.context is not None

    def has_results(self) -> bool:
        """Return True if simulation results are available for querying."""
        return self.simulation_results is not None

    def replace_model(self, ctx: Any, metadata: Any) -> None:
        """Replace the current model with a new one, discarding previous results.

        Args:
            ctx: The new PyNEC nec_context object.
            metadata: The new ModelMetadata describing the antenna model.
        """
        self.context = ctx
        self.model_metadata = metadata
        self.simulation_results = None
        self.rp_call_count = 0

    def store_results(self, results: Any) -> None:
        """Store simulation results from a completed simulation run.

        Args:
            results: The SimulationResults to store.
        """
        self.simulation_results = results

    def clear_results(self) -> None:
        """Clear simulation results without affecting the model."""
        self.simulation_results = None
