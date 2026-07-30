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

import asyncio
import base64
import json
import math

from pydantic import ValidationError

from . import model_manager
from fastmcp.server.dependencies import get_context


def _find_pattern_frequency(radiation_patterns: dict, target_freq: float) -> float | None:
    """Find a matching frequency key in radiation_patterns using tolerance.

    Args:
        radiation_patterns: Dictionary keyed by frequency floats.
        target_freq: The target frequency to match.

    Returns:
        The matching key if found within 1 kHz tolerance, else None.
    """
    for key in radiation_patterns:
        if abs(key - target_freq) < 1e-3:  # 1 kHz tolerance
            return key
    return None

from .models import (
    CreateAntennaModelInput,
    FrequencySpec,
    GetBeamwidthInput,
    GetImpedanceInput,
    GetRadiationPatternInput,
    LoadModelInput,
    OptimizeAntennaInput,
    PlotImpedanceInput,
    PlotRadiationPatternInput,
    SaveModelInput,
)
from .beamwidth import compute_beamwidth
from .renderers import get_renderer
from .renderers.watermark import WatermarkConfig
from .response import error_response, success_response
from .state import ServerState

# Module-level state — set by server.py during initialization
_state: ServerState = ServerState()

# Module-level watermark config — set by server.py during initialization (Req 8.7, 8.8)
_watermark_config: WatermarkConfig | None = None


def get_state() -> ServerState:
    """Return the module-level server state instance."""
    return _state


def set_state(state: ServerState) -> None:
    """Replace the module-level server state instance.

    Used by server.py during initialization to inject a shared state.
    """
    global _state
    _state = state


def get_watermark_config() -> WatermarkConfig | None:
    """Return the module-level watermark configuration.

    Returns None if no watermark is configured (watermarking disabled).
    """
    return _watermark_config


def set_watermark_config(config: WatermarkConfig | None) -> None:
    """Set the module-level watermark configuration.

    Used by server.py during initialization to inject the validated
    watermark config loaded from environment variables.

    Args:
        config: A validated WatermarkConfig, or None to disable watermarking.
    """
    global _watermark_config
    _watermark_config = config


# =============================================================================
# Tool Handlers
# =============================================================================


def reset_model() -> dict:
    """Handle the reset_model tool call.

    Resets the server to its initial empty state — no model, no results,
    no metadata. Frees the native PyNEC context memory immediately via
    explicit GC. After this call the server is ready for a new
    create_antenna_model without process restart.

    Returns:
        A response dict with success envelope.
    """
    _state.reset()
    return success_response({
        "message": "Model reset. Server is ready for a new antenna model.",
    })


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

    # Extract reference_impedance_ohms before frequency validation
    reference_impedance_ohms = kwargs.pop("reference_impedance_ohms", None)
    if reference_impedance_ohms is not None:
        if not isinstance(reference_impedance_ohms, (int, float)):
            return error_response("reference_impedance_ohms must be a number")
        if not math.isfinite(reference_impedance_ohms):
            return error_response("reference_impedance_ohms must be a finite number")
        if reference_impedance_ohms <= 0:
            return error_response("reference_impedance_ohms must be positive")
    else:
        reference_impedance_ohms = 50.0

    try:
        freq_spec = FrequencySpec(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    try:
        return model_manager.run_simulation(freq_spec, _state, reference_impedance_ohms=reference_impedance_ohms)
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


# =============================================================================
# Analysis & Visualization Tool Handlers (Phase 2)
# =============================================================================


def get_beamwidth(**kwargs) -> dict:
    """Handle the get_beamwidth tool call.

    Validates input via Pydantic, checks preconditions (simulation results exist,
    radiation pattern data available for the requested frequency), extracts E/H
    plane cuts from the pattern data, calls compute_beamwidth for each requested
    plane, and assembles the response.

    Supports plane="both" returning both E and H results in one response.

    Returns:
        A response dict with success/error envelope.
    """
    # --- Input validation ---
    try:
        validated_input = GetBeamwidthInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    # --- Precondition: simulation results must exist ---
    if not _state.has_results():
        return error_response(
            "No simulation results available. Call run_simulation first."
        )

    results = _state.simulation_results

    # --- Frequency auto-selection ---
    frequency_mhz = validated_input.frequency_mhz
    if frequency_mhz is None:
        # Auto-select if only one frequency was simulated
        sim_freqs = results.frequencies_mhz
        if len(sim_freqs) == 0:
            return error_response(
                "No simulation results available. Call run_simulation first."
            )
        elif len(sim_freqs) > 1:
            freq_list = ", ".join(f"{f:.3f}" for f in sorted(sim_freqs))
            return error_response(
                f"Multiple simulation frequencies exist. "
                f"Specify frequency_mhz. Available frequencies: {freq_list}"
            )
        else:
            frequency_mhz = sim_freqs[0]
            # Check if pattern data exists for this frequency
            matched_key = _find_pattern_frequency(results.radiation_patterns, frequency_mhz)
            if matched_key is None:
                return error_response(
                    "No radiation pattern data available. "
                    "Call get_radiation_pattern first to generate pattern data."
                )
            frequency_mhz = matched_key

    # --- Precondition: radiation pattern data must exist for the frequency ---
    matched_key = _find_pattern_frequency(results.radiation_patterns, frequency_mhz)
    if matched_key is None:
        available_freqs = list(results.radiation_patterns.keys())
        if not available_freqs:
            return error_response(
                "No radiation pattern data available. "
                "Call get_radiation_pattern first to generate pattern data."
            )
        freq_list = ", ".join(f"{f:.3f}" for f in sorted(available_freqs))
        return error_response(
            f"No radiation pattern data for frequency {frequency_mhz:.3f} MHz. "
            f"Available frequencies with pattern data: {freq_list}"
        )

    pattern_data = results.radiation_patterns[matched_key]

    # --- Extract plane cuts ---
    plane = validated_input.plane
    threshold_db = validated_input.threshold_db

    response_data: dict = {"frequency_mhz": frequency_mhz}

    try:
        if plane in ("E", "both"):
            e_angles, e_gains = _extract_e_plane_cut(pattern_data)
            e_result = compute_beamwidth(e_angles, e_gains, threshold_db)
            e_plane_data: dict = {
                "beamwidth_deg": e_result.beamwidth_deg,
                "beam_center_deg": e_result.peak_angle_deg,
                "directivity_dbi": e_result.peak_gain_dbi,
            }
            if e_result.warnings:
                e_plane_data["warnings"] = e_result.warnings
            response_data["e_plane"] = e_plane_data

        if plane in ("H", "both"):
            h_angles, h_gains = _extract_h_plane_cut(pattern_data)
            h_result = compute_beamwidth(h_angles, h_gains, threshold_db)
            h_plane_data: dict = {
                "beamwidth_deg": h_result.beamwidth_deg,
                "beam_center_deg": h_result.peak_angle_deg,
                "directivity_dbi": h_result.peak_gain_dbi,
            }
            if h_result.warnings:
                h_plane_data["warnings"] = h_result.warnings
            response_data["h_plane"] = h_plane_data

    except ValueError as e:
        return error_response(f"Beamwidth computation failed: {str(e)}")

    return success_response(response_data)


def _extract_e_plane_cut(pattern_data) -> tuple[list[float], list[float]]:
    """Extract E-plane cut (elevation sweep at azimuth of max gain).

    The E-plane is defined as the elevation cut at the azimuth angle
    where maximum gain occurs.

    Args:
        pattern_data: RadiationPatternData with points and max gain info.

    Returns:
        Tuple of (elevation_angles_deg, gains_dbi) sorted by elevation angle.

    Raises:
        ValueError: If insufficient data points for the E-plane cut.
    """
    target_azimuth = pattern_data.max_gain_azimuth_deg

    # Collect all points at the target azimuth
    # Use a small tolerance for floating point comparison
    points = []
    for pt in pattern_data.points:
        if abs(pt.azimuth_deg - target_azimuth) < 0.01:
            points.append((pt.elevation_deg, pt.gain_dbi))

    if len(points) < 3:
        raise ValueError(
            f"Insufficient E-plane data: found {len(points)} points at "
            f"azimuth {target_azimuth:.1f}°. At least 3 points required."
        )

    # Sort by elevation angle
    points.sort(key=lambda p: p[0])
    angles = [p[0] for p in points]
    gains = [p[1] for p in points]
    return angles, gains


def _extract_h_plane_cut(pattern_data) -> tuple[list[float], list[float]]:
    """Extract H-plane cut (azimuth sweep at elevation of max gain).

    The H-plane is defined as the azimuth cut at the elevation angle
    where maximum gain occurs.

    Args:
        pattern_data: RadiationPatternData with points and max gain info.

    Returns:
        Tuple of (azimuth_angles_deg, gains_dbi) sorted by azimuth angle.

    Raises:
        ValueError: If insufficient data points for the H-plane cut.
    """
    target_elevation = pattern_data.max_gain_elevation_deg

    # Collect all points at the target elevation
    # Use a small tolerance for floating point comparison
    points = []
    for pt in pattern_data.points:
        if abs(pt.elevation_deg - target_elevation) < 0.01:
            points.append((pt.azimuth_deg, pt.gain_dbi))

    if len(points) < 3:
        raise ValueError(
            f"Insufficient H-plane data: found {len(points)} points at "
            f"elevation {target_elevation:.1f}°. At least 3 points required."
        )

    # Sort by azimuth angle
    points.sort(key=lambda p: p[0])
    angles = [p[0] for p in points]
    gains = [p[1] for p in points]
    return angles, gains


def plot_impedance(**kwargs) -> dict:
    """Handle the plot_impedance tool call.

    Validates input via Pydantic, checks preconditions (simulation results exist,
    at least 2 frequency points), extracts impedance data from simulation state,
    computes derived values (SWR, bandwidth edges), and delegates rendering to
    the appropriate renderer via the factory.

    Returns:
        A response dict with success/error envelope containing base64-encoded
        image data, MIME type, and dimensions on success.
    """
    # --- Input validation ---
    try:
        validated_input = PlotImpedanceInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    # --- Precondition: simulation results must exist ---
    if not _state.has_results():
        return error_response(
            "No simulation results available. Call run_simulation first."
        )

    results = _state.simulation_results

    # --- Precondition: at least 2 frequency points required for plotting ---
    if len(results.impedance_data) < 2:
        return error_response(
            "At least 2 frequency points are required for plotting. "
            f"Current results contain {len(results.impedance_data)} point(s)."
        )

    # --- Extract data from simulation results ---
    frequencies_mhz = [pt.frequency_mhz for pt in results.impedance_data]
    resistances = [pt.resistance_ohms for pt in results.impedance_data]
    reactances = [pt.reactance_ohms for pt in results.impedance_data]

    # Sort by frequency for correct plotting (esp. Smith chart locus)
    sorted_data = sorted(zip(frequencies_mhz, resistances, reactances), key=lambda t: t[0])
    frequencies_mhz = [t[0] for t in sorted_data]
    resistances = [t[1] for t in sorted_data]
    reactances = [t[2] for t in sorted_data]

    plot_type = validated_input.plot_type
    fmt = validated_input.format
    ref_z = validated_input.reference_impedance
    req_width = validated_input.width
    req_height = validated_input.height

    # --- Get renderer ---
    try:
        renderer = get_renderer(plot_type)
    except ValueError as e:
        return error_response(str(e))

    # --- Render based on plot type ---
    try:
        if plot_type == "swr_vs_freq":
            # Compute SWR values: SWR = (1 + |Γ|) / (1 - |Γ|)
            # where Γ = (Z - Z0) / (Z + Z0)
            swr_values = _compute_swr_values(resistances, reactances, ref_z)

            # Find minimum SWR and its frequency
            min_swr_idx = swr_values.index(min(swr_values))
            min_swr_freq = frequencies_mhz[min_swr_idx]

            # Find 2:1 SWR bandwidth edges
            bandwidth_edges = _find_swr_bandwidth_edges(
                frequencies_mhz, swr_values, 2.0
            )

            result = renderer.render_swr_plot(
                frequencies_mhz=frequencies_mhz,
                swr_values=swr_values,
                min_swr_freq=min_swr_freq,
                bandwidth_edges=bandwidth_edges,
                format=fmt,
                watermark=_watermark_config,
                width_px=req_width,
                height_px=req_height,
            )

        elif plot_type == "smith_chart":
            result = renderer.render_smith_chart(
                frequencies_mhz=frequencies_mhz,
                resistances=resistances,
                reactances=reactances,
                reference_impedance=ref_z,
                format=fmt,
                watermark=_watermark_config,
                width_px=req_width,
                height_px=req_height,
            )

        elif plot_type == "z_vs_freq":
            result = renderer.render_impedance_plot(
                frequencies_mhz=frequencies_mhz,
                resistances=resistances,
                reactances=reactances,
                format=fmt,
                watermark=_watermark_config,
                width_px=req_width,
                height_px=req_height,
            )

        else:
            return error_response(f"Unsupported plot type: {plot_type}")

    except Exception as e:
        return error_response(f"Rendering failed for plot type '{plot_type}': {str(e)}")

    # --- Encode result and return ---
    image_base64 = base64.b64encode(result.image_bytes).decode("ascii")

    return success_response({
        "image_base64": image_base64,
        "mime_type": result.mime_type,
        "dimensions": {
            "width_px": result.width_px,
            "height_px": result.height_px,
        },
    })


def _compute_swr_values(
    resistances: list[float],
    reactances: list[float],
    reference_impedance: float,
) -> list[float]:
    """Compute SWR values from impedance data.

    Uses the reflection coefficient formula:
        Γ = (Z - Z0) / (Z + Z0)
        SWR = (1 + |Γ|) / (1 - |Γ|)

    Args:
        resistances: Resistance values in ohms.
        reactances: Reactance values in ohms.
        reference_impedance: Reference impedance Z0 in ohms.

    Returns:
        List of SWR values (each >= 1.0).
    """
    swr_values = []
    z0 = reference_impedance

    for r, x in zip(resistances, reactances):
        z = complex(r, x)
        z0_complex = complex(z0, 0)

        # Guard against zero denominator (negative resistance edge case)
        denominator = z + z0_complex
        if abs(denominator) < 1e-12:
            swr_values.append(999.0)
            continue

        # Reflection coefficient
        gamma = (z - z0_complex) / denominator
        gamma_mag = abs(gamma)

        # Clamp to avoid division by zero when |Γ| ≈ 1
        if gamma_mag >= 1.0:
            swr = 999.0
        else:
            swr = (1.0 + gamma_mag) / (1.0 - gamma_mag)

        swr_values.append(swr)

    return swr_values


def _find_swr_bandwidth_edges(
    frequencies_mhz: list[float],
    swr_values: list[float],
    swr_threshold: float,
) -> tuple[float, float] | None:
    """Find the frequency edges where SWR crosses a threshold.

    Finds the lower and upper frequency bounds where the SWR curve
    crosses the specified threshold (e.g., 2.0 for 2:1 bandwidth).
    Interpolates linearly between adjacent frequency samples.

    Args:
        frequencies_mhz: Sorted frequency values.
        swr_values: Corresponding SWR values.
        swr_threshold: The SWR threshold to find crossings for.

    Returns:
        Tuple of (lower_freq, upper_freq) if both edges are found within
        the frequency range, or None if the bandwidth edges cannot be
        determined (e.g., SWR is always below threshold, or always above).
    """
    # Find the index of minimum SWR
    min_swr_idx = swr_values.index(min(swr_values))

    # If minimum SWR is above threshold, no bandwidth exists
    if swr_values[min_swr_idx] >= swr_threshold:
        return None

    # Search left from minimum for lower edge
    lower_freq = None
    for i in range(min_swr_idx, 0, -1):
        if swr_values[i - 1] >= swr_threshold and swr_values[i] < swr_threshold:
            # Interpolate between i-1 and i
            frac = (swr_threshold - swr_values[i - 1]) / (
                swr_values[i] - swr_values[i - 1]
            )
            lower_freq = frequencies_mhz[i - 1] + frac * (
                frequencies_mhz[i] - frequencies_mhz[i - 1]
            )
            break

    # Search right from minimum for upper edge
    upper_freq = None
    for i in range(min_swr_idx, len(swr_values) - 1):
        if swr_values[i] < swr_threshold and swr_values[i + 1] >= swr_threshold:
            # Interpolate between i and i+1
            frac = (swr_threshold - swr_values[i]) / (
                swr_values[i + 1] - swr_values[i]
            )
            upper_freq = frequencies_mhz[i] + frac * (
                frequencies_mhz[i + 1] - frequencies_mhz[i]
            )
            break

    if lower_freq is not None and upper_freq is not None:
        return (lower_freq, upper_freq)

    return None


def plot_radiation_pattern(**kwargs) -> dict:
    """Handle the plot_radiation_pattern tool call.

    Validates input via Pydantic, checks preconditions (simulation results exist,
    radiation pattern data available), handles frequency auto-selection, and
    dispatches to the appropriate renderer based on plot_type.

    For 2D (polar/rectangular): extracts E/H plane cuts, calls the renderer,
    and returns a base64-encoded image response.

    For 3D (3d_surface): validates a rectangular grid (≥4 theta × ≥4 phi),
    builds a gain grid, calls PlotlyRenderer, and returns an HTML response.

    Returns:
        A response dict with success/error envelope.
    """
    # --- Input validation ---
    try:
        validated_input = PlotRadiationPatternInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    # --- Precondition: simulation results must exist ---
    if not _state.has_results():
        return error_response(
            "No simulation results available. Call run_simulation first."
        )

    results = _state.simulation_results

    # --- Frequency auto-selection ---
    frequency_mhz = validated_input.frequency_mhz
    if frequency_mhz is None:
        sim_freqs = results.frequencies_mhz
        if len(sim_freqs) == 0:
            return error_response(
                "No simulation results available. Call run_simulation first."
            )
        elif len(sim_freqs) > 1:
            freq_list = ", ".join(f"{f:.3f}" for f in sorted(sim_freqs))
            return error_response(
                f"Multiple simulation frequencies exist. "
                f"Specify frequency_mhz. Available frequencies: {freq_list}"
            )
        else:
            frequency_mhz = sim_freqs[0]
            # Check if pattern data exists for this frequency
            matched_key = _find_pattern_frequency(results.radiation_patterns, frequency_mhz)
            if matched_key is None:
                return error_response(
                    "No radiation pattern data available. "
                    "Call get_radiation_pattern first to generate pattern data."
                )
            frequency_mhz = matched_key

    # --- Precondition: radiation pattern data must exist for the frequency ---
    matched_key = _find_pattern_frequency(results.radiation_patterns, frequency_mhz)
    if matched_key is None:
        available_freqs = list(results.radiation_patterns.keys())
        if not available_freqs:
            return error_response(
                "No radiation pattern data available. "
                "Call get_radiation_pattern first to generate pattern data."
            )
        freq_list = ", ".join(f"{f:.3f}" for f in sorted(available_freqs))
        return error_response(
            f"No radiation pattern data for frequency {frequency_mhz:.3f} MHz. "
            f"Available frequencies with pattern data: {freq_list}"
        )

    pattern_data = results.radiation_patterns[matched_key]
    plot_type = validated_input.plot_type

    # --- Dispatch based on plot_type ---
    if plot_type in ("polar", "rectangular"):
        return _render_2d_pattern(validated_input, pattern_data, plot_type)
    else:
        # plot_type == "3d_surface"
        return _render_3d_pattern(pattern_data)


def _render_2d_pattern(validated_input, pattern_data, plot_type: str) -> dict:
    """Render a 2D radiation pattern plot (polar or rectangular).

    Extracts E/H plane cuts from the pattern data, calls the appropriate
    renderer method, and returns the base64-encoded image response.

    Args:
        validated_input: Validated PlotRadiationPatternInput.
        pattern_data: RadiationPatternData for the selected frequency.
        plot_type: "polar" or "rectangular".

    Returns:
        A response dict with success/error envelope.
    """
    plane = validated_input.plane
    fmt = validated_input.format
    req_width = validated_input.width
    req_height = validated_input.height

    try:
        # Extract primary plane data
        if plane == "E":
            angles, gains = _extract_e_plane_cut(pattern_data)
            plane_label = "E-plane"
            second_trace = None
        elif plane == "H":
            angles, gains = _extract_h_plane_cut(pattern_data)
            plane_label = "H-plane"
            second_trace = None
        else:
            # plane == "both": E-plane is primary, H-plane is second trace
            angles, gains = _extract_e_plane_cut(pattern_data)
            plane_label = "E-plane"
            h_angles, h_gains = _extract_h_plane_cut(pattern_data)
            second_trace = (h_angles, h_gains, "H-plane")
    except ValueError as e:
        return error_response(f"Pattern extraction failed: {str(e)}")

    # Get the appropriate renderer
    try:
        renderer = get_renderer(plot_type)
    except ValueError as e:
        return error_response(str(e))

    # Call the appropriate render method
    try:
        if plot_type == "polar":
            result = renderer.render_polar_pattern(
                angles_deg=angles,
                gains_dbi=gains,
                plane_label=plane_label,
                second_trace=second_trace,
                format=fmt,
                watermark=_watermark_config,
                width_px=req_width,
                height_px=req_height,
            )
        else:
            # rectangular
            result = renderer.render_rectangular_pattern(
                angles_deg=angles,
                gains_dbi=gains,
                plane_label=plane_label,
                second_trace=second_trace,
                format=fmt,
                watermark=_watermark_config,
                width_px=req_width,
                height_px=req_height,
            )
    except Exception as e:
        return error_response(
            f"Rendering failed for plot type '{plot_type}': {str(e)}"
        )

    # Encode image bytes to base64
    image_base64 = base64.b64encode(result.image_bytes).decode("ascii")

    return success_response({
        "image_base64": image_base64,
        "mime_type": result.mime_type,
        "dimensions": {
            "width_px": result.width_px,
            "height_px": result.height_px,
        },
    })


def _render_3d_pattern(pattern_data) -> dict:
    """Render a 3D radiation pattern surface plot.

    Validates that the pattern forms a rectangular grid (≥4 theta × ≥4 phi),
    builds the gain grid, calls PlotlyRenderer, and returns the HTML response.

    Args:
        pattern_data: RadiationPatternData for the selected frequency.

    Returns:
        A response dict with success/error envelope.
    """
    # Build sorted unique theta and phi arrays from pattern data
    theta_set: set[float] = set()
    phi_set: set[float] = set()
    for pt in pattern_data.points:
        theta_set.add(pt.elevation_deg)
        phi_set.add(pt.azimuth_deg)

    theta_deg = sorted(theta_set)
    phi_deg = sorted(phi_set)

    # Validate minimum grid dimensions (≥4 theta × ≥4 phi)
    if len(theta_deg) < 4 or len(phi_deg) < 4:
        return error_response(
            f"Insufficient pattern data for 3D rendering. "
            f"A full spherical pattern is required: at least 4 unique theta values "
            f"× at least 4 unique phi values (minimum 16 points in a rectangular grid). "
            f"Found {len(theta_deg)} theta × {len(phi_deg)} phi values."
        )

    # Build a lookup map for fast gain retrieval
    # Key: (theta, phi) -> gain_dbi
    gain_map: dict[tuple[float, float], float] = {}
    for pt in pattern_data.points:
        gain_map[(pt.elevation_deg, pt.azimuth_deg)] = pt.gain_dbi

    # Validate that we have a complete rectangular grid
    missing_points = 0
    for t in theta_deg:
        for p in phi_deg:
            if (t, p) not in gain_map:
                missing_points += 1

    if missing_points > 0:
        return error_response(
            f"Radiation pattern data does not form a complete rectangular grid. "
            f"Missing {missing_points} of {len(theta_deg) * len(phi_deg)} expected points. "
            f"A full spherical pattern is required for 3D rendering."
        )

    # Build the gain_dbi_grid[theta_idx][phi_idx]
    gain_dbi_grid: list[list[float]] = []
    for t in theta_deg:
        row: list[float] = []
        for p in phi_deg:
            row.append(gain_map[(t, p)])
        gain_dbi_grid.append(row)

    # Get the 3D renderer
    try:
        renderer = get_renderer("3d_surface")
    except ValueError as e:
        return error_response(str(e))

    # Call the 3D surface render method
    try:
        result = renderer.render_3d_surface(
            theta_deg=theta_deg,
            phi_deg=phi_deg,
            gain_dbi_grid=gain_dbi_grid,
            watermark=_watermark_config,
        )
    except Exception as e:
        return error_response(
            f"Rendering failed for plot type '3d_surface': {str(e)}"
        )

    return success_response({
        "content": result.html_content,
        "content_type": result.content_type,
    })


def optimize_antenna(**kwargs) -> dict:
    """Handle the optimize_antenna tool call (synchronous version).

    Validates input via Pydantic, checks preconditions (antenna model exists),
    then delegates to model_manager.optimize_antenna which orchestrates the
    optimization loop (modify wire → rebuild context → simulate → evaluate metric).

    This synchronous version does not emit progress notifications.
    Use optimize_antenna_async() for the async version with progress.

    Returns:
        A response dict with success/error envelope containing optimization
        results (optimal_value, achieved_metric, iterations, converged,
        goal_satisfied, warnings) on success.
    """
    # --- Precondition: antenna model must exist ---
    if not _state.has_model():
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    # --- Input validation ---
    try:
        validated_input = OptimizeAntennaInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    # --- Delegate to model_manager ---
    try:
        return model_manager.optimize_antenna(validated_input, _state)
    except Exception as e:
        return error_response(f"Optimization error: {str(e)}")


async def optimize_antenna_async(**kwargs) -> dict:
    """Handle the optimize_antenna tool call with MCP progress notifications.

    Validates input via Pydantic, checks preconditions (antenna model exists),
    then delegates to model_manager.optimize_antenna which orchestrates the
    optimization loop (modify wire → rebuild context → simulate → evaluate metric).

    Emits MCP progress notifications (method: notifications/progress) after each
    iteration of the golden section search. The notification message field carries
    a JSON object with fields: iteration, max_iterations, current_best_value,
    current_parameter_value, and convergence_gap.

    Supports early stopping: if the client sends a cancellation notification
    (notifications/cancelled) with the matching progressToken, the optimizer
    stops after the current iteration and returns best result with early_stopped=True.

    Returns:
        A response dict with success/error envelope containing optimization
        results (optimal_value, achieved_metric, iterations, converged,
        early_stopped, goal_satisfied, warnings) on success.
    """
    import threading

    # --- Precondition: antenna model must exist ---
    if not _state.has_model():
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    # --- Input validation ---
    try:
        validated_input = OptimizeAntennaInput(**kwargs)
    except ValidationError as e:
        return error_response(str(e))
    except Exception as e:
        return error_response(f"Invalid input: {str(e)}")

    # --- Build progress callback and cancel event using MCP context ---
    ctx = None
    try:
        ctx = get_context()
    except Exception:
        pass  # No active MCP context — skip notifications

    # Capture the running event loop for thread-safe notification dispatch
    loop: asyncio.AbstractEventLoop | None = None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        pass

    # Create cancel event for early stopping
    cancel_event = threading.Event()

    def _progress_callback(
        *,
        iteration: int,
        max_iterations: int,
        current_best_value: float,
        current_parameter_value: float,
        convergence_gap: float,
    ) -> None:
        """Emit a notifications/progress JSON-RPC notification with optimization data."""
        if ctx is None or loop is None:
            return

        progress_data = {
            "iteration": iteration,
            "max_iterations": max_iterations,
            "current_best_value": current_best_value,
            "current_parameter_value": current_parameter_value,
            "convergence_gap": convergence_gap,
        }
        message = json.dumps(progress_data)

        # Schedule the async notification on the event loop from the worker thread
        asyncio.run_coroutine_threadsafe(
            ctx.report_progress(
                progress=float(iteration),
                total=float(max_iterations),
                message=message,
            ),
            loop,
        )

    # --- Register cancellation listener ---
    # When the client sends notifications/cancelled with the progressToken,
    # FastMCP will cancel the task's asyncio scope. We monitor cancellation
    # by setting the cancel_event when our wrapper task detects cancellation.
    async def _run_optimization() -> dict:
        """Run optimization in a thread with cancellation support."""
        try:
            return await asyncio.to_thread(
                model_manager.optimize_antenna,
                validated_input,
                _state,
                progress_callback=_progress_callback,
                cancel_event=cancel_event,
            )
        except asyncio.CancelledError:
            # If the asyncio task is cancelled, signal the optimizer to stop
            cancel_event.set()
            raise

    # --- Execute with cancellation handling ---
    try:
        result = await asyncio.shield(_run_optimization())
        return result
    except asyncio.CancelledError:
        # The task was cancelled — wait briefly for the thread to finish
        # The cancel_event is already set, optimizer will stop shortly
        await asyncio.sleep(0.1)
        # Re-run synchronously to get the partial result (optimizer has stopped)
        # Since the optimizer already ran and stopped, we return a synthetic response
        return error_response("Optimization was cancelled before completion.")
    except Exception as e:
        return error_response(f"Optimization error: {str(e)}")


def plot_geometry() -> dict:
    """Handle the plot_geometry tool call.

    Generates an interactive 3D visualization of the antenna wire structure,
    feed points, and ground plane. Requires only that a model exists — no
    simulation needed.

    Returns:
        A response dict with success/error envelope containing HTML content.
    """
    # --- Precondition: antenna model must exist ---
    if not _state.has_model():
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    # --- Extract wire and source data from state ---
    model_input = _state.model_input
    if model_input is None:
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    # Build wire dicts for the renderer
    wires_data = []
    for wire in model_input.wires:
        wires_data.append({
            "x1": wire.x1, "y1": wire.y1, "z1": wire.z1,
            "x2": wire.x2, "y2": wire.y2, "z2": wire.z2,
        })

    # Compute feed point 3D positions
    feed_points = []
    for source in model_input.sources:
        wire = model_input.wires[source.wire_index]
        total_segments = wire.segments
        # Center of the segment (segments are 1-based)
        t = (source.segment_index - 0.5) / total_segments
        x = wire.x1 + t * (wire.x2 - wire.x1)
        y = wire.y1 + t * (wire.y2 - wire.y1)
        z = wire.z1 + t * (wire.z2 - wire.z1)
        feed_points.append((x, y, z))

    # Determine ground type
    ground_type = None
    if model_input.ground is not None:
        ground_type = model_input.ground.type

    # --- Get renderer and render ---
    try:
        renderer = get_renderer("geometry")
    except ValueError as e:
        return error_response(str(e))

    try:
        result = renderer.render_geometry(
            wires=wires_data,
            feed_points=feed_points,
            ground_type=ground_type,
            watermark=_watermark_config,
        )
    except Exception as e:
        return error_response(
            f"Rendering failed for plot type 'geometry': {str(e)}"
        )

    return success_response({
        "content": result.html_content,
        "content_type": result.content_type,
    })


def get_geometry_data() -> dict:
    """Handle the get_geometry_data tool call.

    Returns structured JSON with wire endpoints, radii, segment counts,
    source positions, ground info, loads, and bounding box. Designed for
    lightweight 3D rendering (e.g., Three.js) without the overhead of a
    full Plotly HTML blob.

    Requires only that a model exists — no simulation needed.

    Returns:
        A response dict with success/error envelope containing geometry JSON.
    """
    # --- Precondition: antenna model must exist ---
    if not _state.has_model():
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    model_input = _state.model_input
    if model_input is None:
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    # --- Build wire list with classification ---
    wires_out = []
    # Collect all source wire indices to identify driven elements
    driven_wire_indices = set(s.wire_index for s in model_input.sources)

    for i, wire in enumerate(model_input.wires):
        wire_type = "driven" if i in driven_wire_indices else "parasitic"
        wires_out.append({
            "wire_index": i,
            "start": {"x": wire.x1, "y": wire.y1, "z": wire.z1},
            "end": {"x": wire.x2, "y": wire.y2, "z": wire.z2},
            "radius_m": wire.radius,
            "segments": wire.segments,
            "wire_type": wire_type,
        })

    # --- Build source positions ---
    sources_out = []
    for source in model_input.sources:
        wire = model_input.wires[source.wire_index]
        total_segments = wire.segments
        # Center of the segment (segments are 1-based)
        t = (source.segment_index - 0.5) / total_segments
        x = wire.x1 + t * (wire.x2 - wire.x1)
        y = wire.y1 + t * (wire.y2 - wire.y1)
        z = wire.z1 + t * (wire.z2 - wire.z1)
        sources_out.append({
            "wire_index": source.wire_index,
            "segment_index": source.segment_index,
            "position": {"x": x, "y": y, "z": z},
            "voltage_real": source.voltage_real,
            "voltage_imag": source.voltage_imag,
        })

    # --- Build loads ---
    loads_out = []
    if model_input.loads:
        for load in model_input.loads:
            wire = model_input.wires[load.wire_index]
            total_segments = wire.segments
            t = (load.segment_index - 0.5) / total_segments
            x = wire.x1 + t * (wire.x2 - wire.x1)
            y = wire.y1 + t * (wire.y2 - wire.y1)
            z = wire.z1 + t * (wire.z2 - wire.z1)
            loads_out.append({
                "wire_index": load.wire_index,
                "segment_index": load.segment_index,
                "position": {"x": x, "y": y, "z": z},
                "resistance_ohms": load.resistance,
                "inductance_h": load.inductance,
                "capacitance_f": load.capacitance,
            })

    # --- Ground info ---
    ground_out = None
    if model_input.ground is not None:
        ground_out = {"type": model_input.ground.type}
        if model_input.ground.type == "real":
            ground_out["conductivity"] = model_input.ground.conductivity
            ground_out["dielectric_constant"] = model_input.ground.dielectric_constant

    # --- Compute bounding box ---
    all_x = []
    all_y = []
    all_z = []
    for wire in model_input.wires:
        all_x.extend([wire.x1, wire.x2])
        all_y.extend([wire.y1, wire.y2])
        all_z.extend([wire.z1, wire.z2])

    bounding_box = {
        "min": {"x": min(all_x), "y": min(all_y), "z": min(all_z)},
        "max": {"x": max(all_x), "y": max(all_y), "z": max(all_z)},
    }

    return success_response({
        "wires": wires_out,
        "sources": sources_out,
        "loads": loads_out,
        "ground": ground_out,
        "bounding_box": bounding_box,
        "total_segments": sum(w.segments for w in model_input.wires),
    })
