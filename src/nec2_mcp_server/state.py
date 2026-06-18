"""Server state management for the NEC2 MCP Server.

Holds the current antenna model context, model metadata, and simulation results.
Enforces lifecycle rules: replacing a model clears previous simulation results.
"""

from __future__ import annotations

import gc
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from nec2_mcp_server.models import CreateAntennaModelInput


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

    model_input: Optional[CreateAntennaModelInput] = field(default=None)
    """Stores the validated model input for serialization by save_model."""

    native_metadata: Optional[dict] = field(default=None)
    """Stores metadata from native load/save (name, description, tags)."""

    comments: Optional[list[str]] = field(default=None)
    """Stores comments from NEC import."""

    def has_model(self) -> bool:
        """Return True if an antenna model is currently loaded."""
        return self.context is not None

    def has_results(self) -> bool:
        """Return True if simulation results are available for querying."""
        return self.simulation_results is not None

    def replace_model(self, ctx: Any, metadata: Any, model_input: Optional[CreateAntennaModelInput] = None) -> None:
        """Replace the current model with a new one, discarding previous results.

        Explicitly clears the old context reference before assigning the new one
        to avoid deferred garbage collection of native PyNEC objects (which can
        cause segfaults if the C++ destructor runs at an unpredictable time).

        Args:
            ctx: The new PyNEC nec_context object.
            metadata: The new ModelMetadata describing the antenna model.
            model_input: Optional validated CreateAntennaModelInput for serialization.
        """
        # Explicitly release the old native context before assigning the new one.
        # This prevents the old C++ nec_context from lingering until Python's
        # cyclic GC collects it (which can happen during idle time and crash the
        # server process with a segfault in the native destructor).
        old_context = self.context
        self.context = None
        self.simulation_results = None
        del old_context
        # Force immediate GC of the native object rather than letting it happen
        # unpredictably during idle time (which causes ClosedResourceError on
        # the client side when the server process dies from a native crash).
        gc.collect()

        # Now assign the new model
        self.context = ctx
        self.model_metadata = metadata
        self.rp_call_count = 0
        self.model_input = model_input
        self.native_metadata = None
        self.comments = None

    def store_results(self, results: Any) -> None:
        """Store simulation results from a completed simulation run.

        Args:
            results: The SimulationResults to store.
        """
        self.simulation_results = results

    def clear_results(self) -> None:
        """Clear simulation results without affecting the model."""
        self.simulation_results = None

    def reset(self) -> None:
        """Reset the server to its initial empty state, freeing all resources.

        Releases the native PyNEC context, clears all simulation results,
        metadata, and model input. After this call the state is identical to
        a freshly constructed ServerState — ready for a new create_antenna_model
        call without restarting the process.

        The explicit del + gc.collect pattern mirrors replace_model and exists
        for the same reason: prevent the C++ nec_context destructor from firing
        at an unpredictable time during idle GC (which can segfault the process).
        """
        old_context = self.context
        self.context = None
        self.simulation_results = None
        self.model_metadata = None
        self.rp_call_count = 0
        self.model_input = None
        self.native_metadata = None
        self.comments = None
        del old_context
        gc.collect()
