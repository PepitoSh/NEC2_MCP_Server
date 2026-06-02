"""MCP Server entry point for the NEC2 Antenna Simulation server.

Creates a FastMCP instance, registers all four tools, and runs over stdio transport.
At startup, verifies that PyNEC is importable — exits with code 1 if not.

Requirements: 5.1, 5.2, 5.3, 5.4
"""

from __future__ import annotations

import sys
from typing import List, Optional

from fastmcp import FastMCP

from .state import ServerState
from . import tools

# ---------------------------------------------------------------------------
# Startup check: verify PyNEC is available (Requirement 5.4)
# ---------------------------------------------------------------------------
try:
    import PyNEC  # noqa: F401
except ImportError:
    print(
        "ERROR: PyNEC is not installed. "
        "Install it with: pip install pynec",
        file=sys.stderr,
    )
    sys.exit(1)

# ---------------------------------------------------------------------------
# Server and state initialization
# ---------------------------------------------------------------------------
mcp = FastMCP(name="nec2-antenna-sim")

# Create a shared ServerState and inject it into the tools module
_state = ServerState()
tools.set_state(_state)


# ---------------------------------------------------------------------------
# Tool registrations (Requirements 5.1, 5.2, 5.3)
# ---------------------------------------------------------------------------


@mcp.tool()
def create_antenna_model(
    wires: List[dict],
    sources: List[dict],
    loads: Optional[List[dict]] = None,
    ground: Optional[dict] = None,
) -> dict:
    """Create a wire antenna model for NEC2 simulation.

    Defines antenna geometry with wires, excitation sources, optional loads,
    and optional ground configuration. Replaces any existing model.

    Args:
        wires: List of wire definitions. Each wire has x1, y1, z1, x2, y2, z2
               (meters), segments (1-2000), and radius (meters, positive).
        sources: List of excitation sources. Each has wire_index (0-based),
                 segment_index (1-based), and optional voltage_real/voltage_imag.
        loads: Optional list of loading elements. Each has wire_index,
               segment_index, and resistance/inductance/capacitance values.
        ground: Optional ground model with type ("free_space", "perfect", "real")
                and parameters for real ground (conductivity, dielectric_constant).

    Returns:
        Response envelope with success/error status and model metadata.
    """
    return tools.create_antenna_model(
        wires=wires, sources=sources, loads=loads, ground=ground
    )


@mcp.tool()
def run_simulation(
    single_mhz: Optional[float] = None,
    list_mhz: Optional[List[float]] = None,
    sweep: Optional[dict] = None,
) -> dict:
    """Run NEC2 simulation at specified frequencies.

    Executes the electromagnetic solver on the current antenna model.
    Exactly one frequency specification must be provided.

    Args:
        single_mhz: A single frequency in MHz (positive).
        list_mhz: A list of frequencies in MHz (1-1000 entries, all positive).
        sweep: A frequency sweep with start_mhz, stop_mhz, step_mhz.

    Returns:
        Response envelope with success/error status and simulation results.
    """
    kwargs: dict = {}
    if single_mhz is not None:
        kwargs["single_mhz"] = single_mhz
    if list_mhz is not None:
        kwargs["list_mhz"] = list_mhz
    if sweep is not None:
        kwargs["sweep"] = sweep
    return tools.run_simulation(**kwargs)


@mcp.tool()
def get_radiation_pattern(
    azimuth: Optional[dict] = None,
    elevation: Optional[dict] = None,
    frequency_mhz: Optional[float] = None,
) -> dict:
    """Retrieve far-field radiation pattern from a completed simulation.

    Returns gain values in dBi for the requested angular range, along with
    maximum gain direction and front-to-back ratio when applicable.

    Args:
        azimuth: Optional angular range for azimuth (start_deg, stop_deg, step_deg).
                 Defaults to 0-360 degrees, step 5.
        elevation: Optional angular range for elevation (start_deg, stop_deg, step_deg).
                   Defaults to 0-180 degrees, step 5.
        frequency_mhz: Optional frequency to select from multi-frequency results.

    Returns:
        Response envelope with radiation pattern data or error.
    """
    kwargs: dict = {}
    if azimuth is not None:
        kwargs["azimuth"] = azimuth
    if elevation is not None:
        kwargs["elevation"] = elevation
    if frequency_mhz is not None:
        kwargs["frequency_mhz"] = frequency_mhz
    return tools.get_radiation_pattern(**kwargs)


@mcp.tool()
def get_impedance(
    reference_impedance: Optional[float] = None,
) -> dict:
    """Retrieve feed-point impedance and SWR data from a completed simulation.

    Returns complex impedance, SWR relative to the reference impedance,
    minimum SWR frequency, and 2:1 SWR bandwidth when applicable.

    Args:
        reference_impedance: Reference impedance in ohms for SWR calculation.
                             Defaults to 50 ohms. Must be positive.

    Returns:
        Response envelope with impedance data or error.
    """
    kwargs: dict = {}
    if reference_impedance is not None:
        kwargs["reference_impedance"] = reference_impedance
    return tools.get_impedance(**kwargs)


@mcp.tool()
def save_model(
    format: str,
    metadata: Optional[dict] = None,
    comments: Optional[List[str]] = None,
) -> dict:
    """Save the current antenna model in the specified format.

    Serializes the current model to either native JSON format (for database storage)
    or NEC2 card deck format (for use with external tools like EZNEC).

    Args:
        format: Output format - "native" for JSON or "nec" for NEC2 card deck.
        metadata: Required for native format (unless previously stored). Object with
                  name (str), description (str), and tags (list of strings).
        comments: Optional comments for NEC format. List of up to 20 strings,
                  each at most 76 characters.

    Returns:
        Response envelope with serialized content or error.
    """
    kwargs: dict = {"format": format}
    if metadata is not None:
        kwargs["metadata"] = metadata
    if comments is not None:
        kwargs["comments"] = comments
    return tools.save_model(**kwargs)


@mcp.tool()
def load_model(format: str, content: str) -> dict:
    """Load an antenna model from the specified format.

    Parses the content and creates a new antenna model, replacing any existing model.
    For native format, simulation results are restored if present.
    For NEC format, previous simulation results are cleared.

    Args:
        format: Input format - "native" for JSON or "nec" for NEC2 card deck.
        content: The serialized model content to parse. Maximum 5,000,000 characters
                 for native format, 1,000,000 for NEC format.

    Returns:
        Response envelope with model metadata or error.
    """
    return tools.load_model(format=format, content=content)


# ---------------------------------------------------------------------------
# Entry point for stdio transport (Requirement 5.1)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    mcp.run()
