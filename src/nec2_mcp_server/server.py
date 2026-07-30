"""MCP Server entry point for the NEC2 Antenna Simulation server.

Creates a FastMCP instance, registers all tools, and runs over stdio transport.
At startup, verifies that PyNEC is importable — exits with code 1 if not.
Loads optional watermark configuration from environment variables.

The server is designed to run indefinitely over stdio pipes. It has NO idle
timeout and will only exit when stdin is closed or an unrecoverable error occurs.

Requirements: 5.1, 5.2, 5.3, 5.4, 7.1, 8.7, 8.8
"""

from __future__ import annotations

import logging
import os
import sys
from typing import List, Optional

from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Logging configuration — all diagnostics go to stderr so they don't corrupt
# the JSON-RPC stdio transport on stdout.
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="[nec2-mcp-server] %(levelname)s %(asctime)s — %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("nec2_mcp_server")

from .state import ServerState
from .renderers.watermark import WatermarkConfig
from . import tools

import atexit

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
# Watermark configuration from environment variables (Requirements 8.7, 8.8)
# ---------------------------------------------------------------------------


def _load_watermark_config() -> Optional[WatermarkConfig]:
    """Load and validate watermark configuration from environment variables.

    Environment variables:
        NEC2_WATERMARK_TEXT — text for watermark (mutually exclusive with image)
        NEC2_WATERMARK_IMAGE_BASE64 — base64 image (mutually exclusive with text)
        NEC2_WATERMARK_OPACITY — opacity (0.05-0.5, default 0.15)
        NEC2_WATERMARK_POSITION — position enum (default "bottom_right")
        NEC2_WATERMARK_FONT_SIZE_PX — font size for text watermarks (default 10)

    Returns:
        A validated WatermarkConfig instance, or None if no watermark is configured.

    Raises:
        SystemExit: If the environment variables are set but invalid.
    """
    text = os.environ.get("NEC2_WATERMARK_TEXT")
    image_base64 = os.environ.get("NEC2_WATERMARK_IMAGE_BASE64")

    # If neither is set, watermark is disabled (opt-in per requirement 8.8)
    if text is None and image_base64 is None:
        return None

    # Build config kwargs from environment
    config_kwargs: dict = {}
    if text is not None:
        config_kwargs["text"] = text
    if image_base64 is not None:
        config_kwargs["image_base64"] = image_base64

    opacity_str = os.environ.get("NEC2_WATERMARK_OPACITY")
    if opacity_str is not None:
        try:
            config_kwargs["opacity"] = float(opacity_str)
        except ValueError:
            print(
                f"ERROR: NEC2_WATERMARK_OPACITY must be a number, got: {opacity_str!r}",
                file=sys.stderr,
            )
            sys.exit(1)

    position = os.environ.get("NEC2_WATERMARK_POSITION")
    if position is not None:
        config_kwargs["position"] = position

    font_size_str = os.environ.get("NEC2_WATERMARK_FONT_SIZE_PX")
    if font_size_str is not None:
        try:
            config_kwargs["font_size_px"] = int(font_size_str)
        except ValueError:
            print(
                f"ERROR: NEC2_WATERMARK_FONT_SIZE_PX must be an integer, got: {font_size_str!r}",
                file=sys.stderr,
            )
            sys.exit(1)

    # Validate via Pydantic model
    try:
        return WatermarkConfig(**config_kwargs)
    except Exception as e:
        print(
            f"ERROR: Invalid watermark configuration: {e}",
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

# Load watermark config from environment and pass to tools module
_watermark_config = _load_watermark_config()
tools.set_watermark_config(_watermark_config)

# ---------------------------------------------------------------------------
# Lifecycle diagnostics — log when the server process is exiting so the parent
# process (which sees ClosedResourceError) can correlate with stderr output.
# ---------------------------------------------------------------------------


def _on_exit():
    logger.info("Server process is shutting down (atexit handler fired).")


atexit.register(_on_exit)
logger.info("NEC2 MCP Server initialized — ready to accept stdio connections.")


# ---------------------------------------------------------------------------
# Tool registrations (Requirements 5.1, 5.2, 5.3)
# ---------------------------------------------------------------------------


@mcp.tool()
def reset_model() -> dict:
    """Reset the server to its initial empty state, freeing all resources.

    Releases the native NEC2 engine context, clears all simulation results
    and model metadata. After this call the server is in the same state as
    immediately after startup — ready for a new create_antenna_model call.

    Use this from a pool manager to reclaim memory between user sessions
    without the cost of restarting the process.

    Returns:
        Response envelope with success confirmation.
    """
    return tools.reset_model()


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
    reference_impedance_ohms: Optional[float] = None,
) -> dict:
    """Run NEC2 simulation at specified frequencies.

    Executes the electromagnetic solver on the current antenna model.
    Exactly one frequency specification must be provided.

    Args:
        single_mhz: A single frequency in MHz (positive).
        list_mhz: A list of frequencies in MHz (1-1000 entries, all positive).
        sweep: A frequency sweep with start_mhz, stop_mhz, step_mhz.
        reference_impedance_ohms: Reference impedance in ohms for SWR
                                   calculation in results. Defaults to 50.
                                   Supports 75 for different coax types.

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
    if reference_impedance_ohms is not None:
        kwargs["reference_impedance_ohms"] = reference_impedance_ohms
    return tools.run_simulation(**kwargs)


@mcp.tool()
def get_radiation_pattern(
    azimuth: Optional[dict] = None,
    elevation: Optional[dict] = None,
    frequency_mhz: Optional[float] = None,
) -> dict:
    """Retrieve far-field radiation pattern from a completed simulation.

    Returns structured spherical data with gain in both dBi and linear scale.
    Each pattern point includes theta (elevation from Z-axis, NEC2 convention),
    phi (azimuth from X-axis), gain_dbi, and gain_linear (critical for 3D
    surface radius mapping).

    Also returns pre-computed e_plane_cut and h_plane_cut arrays for 2D polar
    plots, and a summary object with max gain, direction, F/B ratio,
    beamwidths, and estimated efficiency.

    Args:
        azimuth: Optional angular range for azimuth (start_deg, stop_deg, step_deg).
                 Defaults to 0-360 degrees, step 5. Use step 2 for ~16K points.
        elevation: Optional angular range for elevation (start_deg, stop_deg, step_deg).
                   Defaults to 0-180 degrees, step 5. Use step 2 for ~16K points.
        frequency_mhz: Optional frequency to select from multi-frequency results.

    Returns:
        Response envelope with pattern[], e_plane_cut[], h_plane_cut[],
        and summary object, or error.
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


@mcp.tool()
def get_beamwidth(
    frequency_mhz: Optional[float] = None,
    plane: str = "both",
    threshold_db: float = 3.0,
) -> dict:
    """Compute antenna beamwidth from existing radiation pattern data.

    Calculates the angular width of the main lobe at a specified threshold
    below peak gain, in the E-plane, H-plane, or both.

    Args:
        frequency_mhz: Frequency in MHz to analyze. If omitted, auto-selects
                       when only one frequency has pattern data available.
        plane: Which plane(s) to compute beamwidth for. One of "E", "H",
               or "both" (default "both").
        threshold_db: Gain drop in dB from peak that defines the beamwidth
                      edges. Must be > 0 and <= 40. Default is 3.0 (-3dB beamwidth).

    Returns:
        Response envelope with beamwidth data (beamwidth_deg, beam_center_deg,
        directivity_dbi) for each requested plane, or error.
    """
    kwargs: dict = {}
    if frequency_mhz is not None:
        kwargs["frequency_mhz"] = frequency_mhz
    kwargs["plane"] = plane
    kwargs["threshold_db"] = threshold_db
    return tools.get_beamwidth(**kwargs)


@mcp.tool()
def plot_impedance(
    plot_type: str,
    format: str = "svg",
    reference_impedance: float = 50.0,
    width: int = 800,
    height: int = 600,
) -> dict:
    """Generate an impedance-related plot from simulation results.

    Produces SWR vs frequency, Smith chart, or impedance vs frequency plots
    as SVG (default) or PNG images.

    Args:
        plot_type: Type of impedance plot to generate. One of "swr_vs_freq",
                   "smith_chart", or "z_vs_freq".
        format: Output image format - "svg" (default) or "png".
        reference_impedance: Reference impedance in ohms for SWR calculation
                             and Smith chart normalization. Default 50.0. Must be positive.
        width: Image width in pixels (100–2000). Default 800.
        height: Image height in pixels (100–2000). Default 600.

    Returns:
        Response envelope with base64-encoded image data, MIME type, and
        dimensions on success, or error.
    """
    kwargs: dict = {"plot_type": plot_type, "format": format}
    kwargs["reference_impedance"] = reference_impedance
    kwargs["width"] = width
    kwargs["height"] = height
    return tools.plot_impedance(**kwargs)


@mcp.tool()
def plot_radiation_pattern(
    plot_type: str,
    frequency_mhz: Optional[float] = None,
    plane: str = "both",
    format: str = "svg",
    width: int = 800,
    height: int = 600,
) -> dict:
    """Generate a radiation pattern plot from simulation results.

    Produces 2D polar or rectangular plots (SVG/PNG) or an interactive
    3D surface visualization (self-contained HTML).

    Args:
        plot_type: Type of radiation pattern plot. One of "polar",
                   "rectangular", or "3d_surface".
        frequency_mhz: Frequency in MHz to plot. If omitted and only one
                       frequency exists in results, that frequency is used.
                       Required when multiple frequencies exist.
        plane: Which cut plane to plot for 2D types. One of "E", "H",
               or "both" (default "both"). Ignored for 3d_surface.
        format: Output image format for 2D plots - "svg" (default) or "png".
                Ignored for 3d_surface (always returns HTML).
        width: Image width in pixels (100–2000). Default 800.
                Ignored for 3d_surface.
        height: Image height in pixels (100–2000). Default 600.
                 Ignored for 3d_surface.

    Returns:
        Response envelope with base64-encoded image (2D) or HTML content (3D)
        on success, or error.
    """
    kwargs: dict = {"plot_type": plot_type}
    if frequency_mhz is not None:
        kwargs["frequency_mhz"] = frequency_mhz
    kwargs["plane"] = plane
    kwargs["format"] = format
    kwargs["width"] = width
    kwargs["height"] = height
    return tools.plot_radiation_pattern(**kwargs)


@mcp.tool()
async def optimize_antenna(
    parameter: dict,
    target: dict,
    tolerance: Optional[float] = None,
    max_iterations: Optional[int] = None,
) -> dict:
    """Optimize a single antenna parameter against a target metric.

    Iteratively adjusts one geometric property of a wire to minimize SWR,
    maximize gain, or reach a target impedance using golden section search.

    Args:
        parameter: Required object specifying what to vary. Must include:
                   wire_index (int, 0-based), property (one of "length",
                   "height", "x1", "y1", "z1", "x2", "y2", "z2"), and
                   bounds ([min, max] in meters, min < max).
        target: Required object specifying the optimization goal. Must include:
                metric (one of "min_swr", "max_gain", "target_impedance"),
                frequency_mhz (positive float). Optional: threshold (goal
                satisfaction threshold), target_real and target_imag (required
                for "target_impedance" metric).
        tolerance: Optional convergence criterion in meters (positive float,
                   default 0.001). Optimization stops when search interval
                   is smaller than tolerance.
        max_iterations: Optional maximum number of simulation evaluations
                        (integer 1-500, default 50).

    Returns:
        Response envelope with optimization results (optimal_value,
        achieved_metric, iterations, converged, goal_satisfied, warnings)
        or error.
    """
    kwargs: dict = {"parameter": parameter, "target": target}
    if tolerance is not None:
        kwargs["tolerance"] = tolerance
    if max_iterations is not None:
        kwargs["max_iterations"] = max_iterations
    return await tools.optimize_antenna_async(**kwargs)


@mcp.tool()
def plot_geometry() -> dict:
    """Generate an interactive 3D visualization of the antenna wire structure.

    Renders the current antenna model's wire geometry, feed point locations,
    and ground plane (if applicable) as a self-contained HTML document with
    embedded Plotly.js. No simulation is required — only a model must exist.

    Returns:
        Response envelope with self-contained HTML content on success, or error.
    """
    return tools.plot_geometry()


@mcp.tool()
def get_geometry_data() -> dict:
    """Return structured JSON geometry data for the current antenna model.

    Provides wire endpoints (meters), radius, segment count, wire type
    (driven/parasitic), source positions, ground info, loads, and bounding
    box. Designed for lightweight 3D rendering (e.g., Three.js) without the
    overhead of a full Plotly HTML blob.

    No simulation is required — only a model must exist.

    Returns:
        Response envelope with structured geometry JSON on success, or error.
    """
    return tools.get_geometry_data()


# ---------------------------------------------------------------------------
# Entry point for stdio transport (Requirement 5.1)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    mcp.run()
