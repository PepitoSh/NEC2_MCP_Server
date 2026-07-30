"""Model manager: translates validated domain objects into PyNEC API calls.

This module implements the core simulation logic:
- create_model: builds a PyNEC nec_context from validated input
- run_simulation: configures frequencies and executes the NEC2 solver
- get_radiation_pattern: extracts gain data and computes pattern metrics
- get_impedance: calculates SWR, min-SWR frequency, and 2:1 bandwidth
"""

from __future__ import annotations

import copy
import math
from typing import Callable, List, Optional

from .models import (
    CreateAntennaModelInput,
    FrequencySpec,
    GetImpedanceInput,
    GetRadiationPatternInput,
    ImpedancePoint,
    LoadModelInput,
    ModelMetadata,
    NativeMetadataInput,
    OptimizeAntennaInput,
    RadiationPatternData,
    RadiationPatternPoint,
    SaveModelInput,
    SimulationResults,
    WireDefinition,
)
from .native_serializer import deserialize_native, NativeFormatError, serialize_native
from .nec_formatter import format_nec_deck
from .nec_parser import parse_nec_deck, NecParseError
from .optimizer import golden_section_search
from .response import error_response, success_response
from .state import ServerState

# Conditional PyNEC import — allows the module to load even if PyNEC is missing.
try:
    import PyNEC

    PYNEC_AVAILABLE = True
except ImportError:
    PYNEC_AVAILABLE = False


# =============================================================================
# Task 4.1: Model creation
# Requirements: 1.1, 1.3, 1.4, 1.5, 1.6, 1.7, 5.5, 5.6
# =============================================================================


def create_model(input: CreateAntennaModelInput, state: ServerState) -> dict:
    """Build a PyNEC antenna model from validated input and store in server state.

    Creates a nec_context, adds wires, configures ground, excitation sources,
    and loads. Replaces any existing model and discards previous results.

    Args:
        input: Validated antenna model definition.
        state: Server state to store the new model in.

    Returns:
        A success_response with model metadata, or an error_response on failure.
    """
    if not PYNEC_AVAILABLE:
        return error_response("PyNEC is not installed. Cannot create antenna model.")

    try:
        context = PyNEC.nec_context()
        geo = context.get_geometry()

        # Add wires — tags are 1-based
        for i, wire in enumerate(input.wires):
            tag = i + 1
            geo.wire(
                tag,
                wire.segments,
                wire.x1, wire.y1, wire.z1,
                wire.x2, wire.y2, wire.z2,
                wire.radius,
                1.0,  # ratio_start
                1.0,  # ratio_end
            )

        # Determine ground flag for geometry_complete
        ground = input.ground
        ground_type = ground.type if ground else "free_space"
        ground_flag = 0 if ground_type == "free_space" else 1

        context.geometry_complete(ground_flag)

        # Configure ground card
        if ground_type == "free_space":
            context.gn_card(-1, 0, 0, 0, 0, 0, 0, 0)
        elif ground_type == "perfect":
            context.gn_card(1, 0, 0, 0, 0, 0, 0, 0)
        elif ground_type == "real":
            context.gn_card(
                2, 0,
                ground.dielectric_constant,
                ground.conductivity,
                0, 0, 0, 0,
            )

        # Add excitation sources
        for source in input.sources:
            wire_tag = source.wire_index + 1  # convert 0-based index to 1-based tag
            context.ex_card(
                0,  # excitation type: voltage source
                wire_tag,
                source.segment_index,
                0,  # approximation flag
                source.voltage_real,
                source.voltage_imag,
                0.0, 0.0, 0.0, 0.0,
            )

        # Add loads
        if input.loads:
            for load in input.loads:
                wire_tag = load.wire_index + 1
                context.ld_card(
                    0,  # load type: series RLC
                    wire_tag,
                    load.segment_index,
                    load.segment_index,
                    load.resistance,
                    load.inductance,
                    load.capacitance,
                )

        # Compute metadata
        total_segments = sum(w.segments for w in input.wires)
        metadata = ModelMetadata(
            wire_count=len(input.wires),
            source_count=len(input.sources),
            load_count=len(input.loads) if input.loads else 0,
            ground_type=ground_type,
            total_segments=total_segments,
        )

        # Store in server state (clears previous results)
        state.replace_model(context, metadata, model_input=input)

        return success_response({
            "message": "Antenna model created successfully.",
            "wire_count": metadata.wire_count,
            "source_count": metadata.source_count,
            "load_count": metadata.load_count,
            "ground_type": metadata.ground_type,
            "total_segments": metadata.total_segments,
        })

    except Exception as e:
        return error_response(f"NEC2 solver error: {str(e)}")


# =============================================================================
# Task 4.2: Simulation execution
# Requirements: 2.1, 2.2, 2.3, 2.9
# =============================================================================


def _resolve_frequencies(freq_spec: FrequencySpec) -> List[float]:
    """Convert a FrequencySpec into a flat list of frequencies in MHz.

    For sweeps, always includes stop_mhz as the final point even if the step
    doesn't land exactly on it.
    """
    if freq_spec.single_mhz is not None:
        return [freq_spec.single_mhz]
    elif freq_spec.list_mhz is not None:
        return list(freq_spec.list_mhz)
    elif freq_spec.sweep is not None:
        sweep = freq_spec.sweep
        freqs: List[float] = []
        current = sweep.start_mhz
        while current <= sweep.stop_mhz + sweep.step_mhz * 1e-9:
            freqs.append(round(current, 10))
            current += sweep.step_mhz
        # Always include stop_mhz if not already present (inclusive endpoint)
        if freqs and abs(freqs[-1] - sweep.stop_mhz) > sweep.step_mhz * 1e-6:
            freqs.append(sweep.stop_mhz)
        return freqs
    return []


def run_simulation(freq_spec: FrequencySpec, state: ServerState, reference_impedance_ohms: float = 50.0) -> dict:
    """Execute the NEC2 solver for the given frequency specification.

    Solves each frequency individually using fr_card + rp_card pairs to ensure
    correct result indexing. This avoids mislabeling issues with native sweep
    mode when the step doesn't land exactly on stop_mhz.

    Args:
        freq_spec: Validated frequency specification.
        state: Server state containing the current antenna model.
        reference_impedance_ohms: Reference impedance for SWR calculation.
            Defaults to 50 ohms.

    Returns:
        A success_response with simulation summary and impedance data.
    """
    if not state.has_model():
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    if not PYNEC_AVAILABLE:
        return error_response("PyNEC is not installed. Cannot run simulation.")

    try:
        context = state.context
        frequencies = _resolve_frequencies(freq_spec)

        if not frequencies:
            return error_response("No frequencies resolved from specification.")

        n_freq = len(frequencies)
        impedance_data: List[ImpedancePoint] = []

        # Get the current rp_call_count to track cumulative index.
        # This ensures correct indexing even after multiple run_simulation calls.
        base_rp_count = getattr(state, 'rp_call_count', 0)

        # Unified approach: solve each frequency individually.
        # This avoids native sweep mode mislabeling and ensures each frequency
        # gets its own fr_card+rp_card pair with correct result indexing.
        for i, freq in enumerate(frequencies):
            context.fr_card(0, 1, freq, 0)
            context.rp_card(0, 1, 1, 0, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

            result_idx = base_rp_count + i
            ipt = context.get_input_parameters(result_idx)
            z = ipt.get_impedance()
            if hasattr(z, '__len__') and len(z) > 0:
                r = z[0].real
                x = z[0].imag
            else:
                r = complex(z).real
                x = complex(z).imag
            impedance_data.append(ImpedancePoint(
                frequency_mhz=freq,
                resistance_ohms=r,
                reactance_ohms=x,
            ))

        # Update cumulative rp_call_count
        state.rp_call_count = base_rp_count + n_freq

        results = SimulationResults(
            frequencies_mhz=frequencies,
            impedance_data=impedance_data,
            has_radiation_pattern=False,
            radiation_patterns={},
        )
        state.store_results(results)

        # Best-effort convergence warning detection:
        # NEC2 can produce negative resistance values when the model has
        # convergence issues (e.g., segments too short relative to wavelength).
        warnings = []
        for pt in impedance_data:
            if pt.resistance_ohms < 0:
                warnings.append({
                    "type": "convergence",
                    "frequency_mhz": pt.frequency_mhz,
                    "detail": "Negative resistance indicates possible convergence issue",
                })

        response = {
            "message": "Simulation completed successfully.",
            "frequency_count": n_freq,
            "frequencies_mhz": frequencies,
            "reference_impedance_ohms": reference_impedance_ohms,
            "impedance": [
                {
                    "frequency_mhz": pt.frequency_mhz,
                    "resistance_ohms": pt.resistance_ohms,
                    "reactance_ohms": pt.reactance_ohms,
                    "swr": _calculate_swr(pt.resistance_ohms, pt.reactance_ohms, reference_impedance_ohms),
                }
                for pt in impedance_data
            ],
        }
        if warnings:
            response["warnings"] = warnings

        return success_response(response)

    except Exception as e:
        return error_response(f"NEC2 solver error: {str(e)}")


# =============================================================================
# Task 4.3: Radiation pattern extraction
# Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.7
# =============================================================================


def get_radiation_pattern(
    input: GetRadiationPatternInput, state: ServerState
) -> dict:
    """Extract radiation pattern data from simulation results.

    Configures the RP card with the requested angular ranges, extracts gain
    data, computes max gain direction and front-to-back ratio.

    Args:
        input: Validated radiation pattern request parameters.
        state: Server state containing simulation results.

    Returns:
        A success_response with pattern data, or an error_response.
    """
    if not state.has_results():
        return error_response(
            "No simulation results available. Call run_simulation first."
        )

    if not PYNEC_AVAILABLE:
        return error_response("PyNEC is not installed. Cannot extract radiation pattern.")

    try:
        results = state.simulation_results
        context = state.context

        # Determine which frequency to use
        if input.frequency_mhz is not None:
            # Find the matching frequency index
            target_freq = input.frequency_mhz
            freq_index = None
            for i, f in enumerate(results.frequencies_mhz):
                if abs(f - target_freq) < 1e-6:
                    freq_index = i
                    break
            if freq_index is None:
                available = ", ".join(f"{f:.3f}" for f in results.frequencies_mhz)
                return error_response(
                    f"Frequency {target_freq} MHz not found in simulation results. "
                    f"Available frequencies: {available}"
                )
            selected_freq = target_freq
        else:
            # Default to first frequency
            freq_index = 0
            selected_freq = results.frequencies_mhz[0]

        # Resolve angular ranges (defaults: azimuth 0-360 step 5, elevation 0-180 step 5)
        if input.azimuth is not None:
            az_start = input.azimuth.start_deg
            az_stop = input.azimuth.stop_deg
            az_step = input.azimuth.step_deg
        else:
            az_start = 0.0
            az_stop = 360.0
            az_step = 5.0

        if input.elevation is not None:
            el_start = input.elevation.start_deg
            el_stop = input.elevation.stop_deg
            el_step = input.elevation.step_deg
        else:
            el_start = 0.0
            el_stop = 180.0
            el_step = 5.0

        # Calculate number of theta (elevation) and phi (azimuth) points
        # Use floor + 1 to avoid overshooting the stop angle
        n_theta = int((el_stop - el_start) / el_step) + 1
        n_phi = int((az_stop - az_start) / az_step) + 1

        # Re-run simulation at the specific frequency to get radiation pattern
        context.fr_card(0, 1, selected_freq, 0)

        # Configure rp_card:
        # rp_card(calc_mode, n_theta, n_phi, output_format, normalization, D, A,
        #         theta0, phi0, delta_theta, delta_phi, radial_distance, gain_norm)
        context.rp_card(
            0,        # calc_mode: normal
            n_theta,  # number of theta (elevation) values
            n_phi,    # number of phi (azimuth) values
            0,        # output_format
            0,        # normalization
            0, 0,     # D, A
            el_start, # theta0 (elevation start)
            az_start, # phi0 (azimuth start)
            el_step,  # delta_theta
            az_step,  # delta_phi
            0.0,      # radial_distance
            0.0,      # gain_norm
        )

        # Extract radiation pattern data
        # Use the tracked rp_call_count to know the correct index.
        # The rp_card we just called is at index = state.rp_call_count
        # (since run_simulation set rp_call_count to the number of rp_cards it made)
        rp_index = getattr(state, 'rp_call_count', 0)
        # Update the count for future calls
        state.rp_call_count = rp_index + 1

        rp = None
        try:
            rp = context.get_radiation_pattern(rp_index)
        except Exception:
            pass

        # Fallback: scan for matching dimensions if direct index failed
        if rp is None or rp.get_ntheta() != n_theta or rp.get_nphi() != n_phi:
            for rp_idx in range(20, -1, -1):
                try:
                    candidate = context.get_radiation_pattern(rp_idx)
                    if candidate is not None and candidate.get_ntheta() == n_theta and candidate.get_nphi() == n_phi:
                        rp = candidate
                        break
                except Exception:
                    continue

        if rp is None:
            return error_response("Failed to retrieve radiation pattern from NEC2 solver.")

        # Get gain data — PyNEC's get_gain_tot() returns a flat numpy array
        # of length n_theta * n_phi, indexed as: theta_idx * n_phi + phi_idx
        # (phi varies fastest for each theta value)
        gains_db = rp.get_gain_tot()

        # Build pattern points
        points: List[RadiationPatternPoint] = []
        max_gain = -float("inf")
        max_az = 0.0
        max_el = 0.0

        for theta_idx in range(n_theta):
            for phi_idx in range(n_phi):
                elevation = el_start + theta_idx * el_step
                azimuth = az_start + phi_idx * az_step

                # Clamp to requested bounds to prevent floating-point overshoot
                elevation = min(elevation, el_stop)
                azimuth = min(azimuth, az_stop)

                # Flat array: index = theta_idx * n_phi + phi_idx
                flat_idx = theta_idx * n_phi + phi_idx
                if flat_idx < len(gains_db):
                    gain = float(gains_db[flat_idx])
                else:
                    gain = 0.0

                points.append(RadiationPatternPoint(
                    azimuth_deg=azimuth,
                    elevation_deg=elevation,
                    gain_dbi=gain,
                ))

                if gain > max_gain:
                    max_gain = gain
                    max_az = azimuth
                    max_el = elevation

        # Collect unique theta/phi values for later analysis
        theta_deg_unique = sorted(set(pt.elevation_deg for pt in points))
        phi_deg_unique = sorted(set(pt.azimuth_deg for pt in points))

        # Compute front-to-back ratio
        # Find gain at (max_az + 180) % 360, same elevation
        front_to_back: Optional[float] = None
        opposite_az = (max_az + 180.0) % 360.0

        for pt in points:
            if (abs(pt.azimuth_deg - opposite_az) < 1e-6 and
                    abs(pt.elevation_deg - max_el) < 1e-6):
                diff = max_gain - pt.gain_dbi
                if diff >= 3.0:
                    front_to_back = diff
                break

        # Store pattern in results
        pattern_data = RadiationPatternData(
            points=points,
            max_gain_dbi=max_gain,
            max_gain_azimuth_deg=max_az,
            max_gain_elevation_deg=max_el,
            front_to_back_ratio_db=front_to_back,
        )
        results.radiation_patterns[selected_freq] = pattern_data
        results.has_radiation_pattern = True

        # --- Build enhanced response with gain_linear, plane cuts, summary ---

        # Build pattern array with gain_linear
        pattern_list = []
        for pt in points:
            gain_linear = 10.0 ** (pt.gain_dbi / 10.0)
            pattern_list.append({
                "theta_deg": pt.elevation_deg,
                "phi_deg": pt.azimuth_deg,
                "gain_dbi": pt.gain_dbi,
                "gain_linear": gain_linear,
            })

        # Pre-compute E-plane cut (elevation sweep at azimuth of max gain)
        e_plane_cut = []
        for pt in points:
            if abs(pt.azimuth_deg - max_az) < 1e-6:
                e_plane_cut.append({
                    "theta_deg": pt.elevation_deg,
                    "gain_dbi": pt.gain_dbi,
                    "gain_linear": 10.0 ** (pt.gain_dbi / 10.0),
                })
        e_plane_cut.sort(key=lambda p: p["theta_deg"])

        # Pre-compute H-plane cut (azimuth sweep at elevation of max gain)
        h_plane_cut = []
        for pt in points:
            if abs(pt.elevation_deg - max_el) < 1e-6:
                h_plane_cut.append({
                    "phi_deg": pt.azimuth_deg,
                    "gain_dbi": pt.gain_dbi,
                    "gain_linear": 10.0 ** (pt.gain_dbi / 10.0),
                })
        h_plane_cut.sort(key=lambda p: p["phi_deg"])

        # Compute beamwidths from plane cuts
        e_beamwidth = _compute_beamwidth_from_cut(
            [p["theta_deg"] for p in e_plane_cut],
            [p["gain_dbi"] for p in e_plane_cut],
        ) if len(e_plane_cut) >= 3 else None

        h_beamwidth = _compute_beamwidth_from_cut(
            [p["phi_deg"] for p in h_plane_cut],
            [p["gain_dbi"] for p in h_plane_cut],
        ) if len(h_plane_cut) >= 3 else None

        # Calculate radiation efficiency estimate (ratio of gain to directivity)
        # For NEC2, total gain already includes efficiency
        # We approximate efficiency from the pattern integral if we have full sphere
        efficiency = None
        if len(theta_deg_unique) >= 3 and len(phi_deg_unique) >= 3:
            # Numerical integration of pattern over sphere for directivity estimate
            try:
                total_power = 0.0
                for theta_idx in range(n_theta):
                    theta_rad = math.radians(el_start + theta_idx * el_step)
                    sin_theta = math.sin(theta_rad)
                    for phi_idx in range(n_phi):
                        flat_idx = theta_idx * n_phi + phi_idx
                        if flat_idx < len(gains_db):
                            g_linear = 10.0 ** (float(gains_db[flat_idx]) / 10.0)
                            total_power += g_linear * sin_theta * math.radians(el_step) * math.radians(az_step)
                if total_power > 0:
                    directivity_linear = 4.0 * math.pi * (10.0 ** (max_gain / 10.0)) / total_power
                    # Efficiency = gain / directivity
                    if directivity_linear > 0:
                        efficiency = (10.0 ** (max_gain / 10.0)) / directivity_linear
                        efficiency = min(max(efficiency, 0.0), 1.0)
            except (OverflowError, ZeroDivisionError):
                pass

        # Build summary object
        summary: dict = {
            "max_gain_dbi": max_gain,
            "max_gain_direction": {
                "theta_deg": max_el,
                "phi_deg": max_az,
            },
        }
        if front_to_back is not None:
            summary["front_to_back_ratio_db"] = front_to_back
        if e_beamwidth is not None:
            summary["e_plane_beamwidth_deg"] = e_beamwidth
        if h_beamwidth is not None:
            summary["h_plane_beamwidth_deg"] = h_beamwidth
        if efficiency is not None:
            summary["estimated_efficiency"] = round(efficiency, 4)

        # Build response
        response_data: dict = {
            "frequency_mhz": selected_freq,
            "pattern": pattern_list,
            "e_plane_cut": e_plane_cut,
            "h_plane_cut": h_plane_cut,
            "summary": summary,
            # Backward-compatible fields
            "max_gain": {
                "gain_dbi": max_gain,
                "azimuth_deg": max_az,
                "elevation_deg": max_el,
            },
        }

        if front_to_back is not None:
            response_data["front_to_back_ratio_db"] = front_to_back

        return success_response(response_data)

    except Exception as e:
        return error_response(f"NEC2 solver error: {str(e)}")


# =============================================================================
# Task 4.4: Impedance and SWR calculations
# Requirements: 4.1, 4.2, 4.3, 4.4, 4.5
# =============================================================================


def _calculate_swr(resistance: float, reactance: float, z0: float) -> float:
    """Calculate SWR from complex impedance and reference impedance.

    SWR = (1 + |Γ|) / (1 - |Γ|) where Γ = (Z - Z₀) / (Z + Z₀)
    Result is always >= 1.0. Capped at 999.99 to ensure JSON compliance.
    """
    z = complex(resistance, reactance)
    z_ref = complex(z0, 0)

    denominator = z + z_ref
    if abs(denominator) == 0:
        return 999.99

    gamma = (z - z_ref) / denominator
    gamma_mag = abs(gamma)

    if gamma_mag >= 1.0:
        return 999.99

    swr = (1.0 + gamma_mag) / (1.0 - gamma_mag)
    return min(max(swr, 1.0), 999.99)


def _interpolate_swr_crossing(
    freq1: float, swr1: float, freq2: float, swr2: float, target_swr: float
) -> float:
    """Linear interpolation to find frequency where SWR crosses target value."""
    if abs(swr2 - swr1) < 1e-12:
        return (freq1 + freq2) / 2.0
    fraction = (target_swr - swr1) / (swr2 - swr1)
    return freq1 + fraction * (freq2 - freq1)


def get_impedance(input: GetImpedanceInput, state: ServerState) -> dict:
    """Calculate impedance, SWR, min-SWR frequency, and 2:1 bandwidth.

    When the minimum SWR occurs at a sweep edge (suggesting resonance is
    outside the sweep range), performs a quick successive-approximation
    search to locate the nearest resonant frequency and includes it in
    the response as ``estimated_resonance``.

    Args:
        input: Validated impedance request parameters.
        state: Server state containing simulation results.

    Returns:
        A success_response with impedance data, or an error_response.
    """
    if not state.has_results():
        return error_response(
            "No simulation results available. Call run_simulation first."
        )

    results = state.simulation_results
    z0 = input.reference_impedance if input.reference_impedance is not None else 50.0

    # Calculate SWR for each frequency
    impedance_entries = []
    min_swr = float("inf")
    min_swr_freq = 0.0

    for point in results.impedance_data:
        swr = _calculate_swr(point.resistance_ohms, point.reactance_ohms, z0)
        impedance_entries.append({
            "frequency_mhz": point.frequency_mhz,
            "resistance_ohms": point.resistance_ohms,
            "reactance_ohms": point.reactance_ohms,
            "swr": swr,
        })
        if swr < min_swr:
            min_swr = swr
            min_swr_freq = point.frequency_mhz

    # Sort by frequency for correct bandwidth calculation
    impedance_entries.sort(key=lambda e: e["frequency_mhz"])

    # Build response
    response_data: dict = {
        "reference_impedance_ohms": z0,
        "impedance": impedance_entries,
        "min_swr": {
            "frequency_mhz": min_swr_freq,
            "swr": min_swr,
        },
    }

    # Compute 2:1 SWR bandwidth via linear interpolation
    bandwidth = _compute_bandwidth(impedance_entries, target_swr=2.0)
    if bandwidth is not None:
        response_data["bandwidth_2to1_swr"] = bandwidth

    # If min SWR is at a sweep edge, approximate the nearest resonance
    if len(impedance_entries) >= 2 and PYNEC_AVAILABLE and state.has_model():
        resonance = _approximate_resonance_if_needed(
            impedance_entries, state, z0
        )
        if resonance is not None:
            response_data["estimated_resonance"] = resonance

    return success_response(response_data)


def _approximate_resonance_if_needed(
    impedance_entries: List[dict],
    state: ServerState,
    z0: float,
) -> Optional[dict]:
    """Approximate nearest resonance when min SWR is at a sweep edge.

    Uses bisection on reactance zero-crossing. First expands outward from
    the edge to bracket a sign change in reactance, then bisects to find
    the crossing within a tolerance of ~1 kHz.

    Only triggers when min SWR occurs at the first or last frequency in
    the sweep (indicating resonance lies outside the measured range).

    Does not modify state.simulation_results — operates on the existing
    PyNEC context with additional fr_card/rp_card calls.

    Args:
        impedance_entries: Sorted list of impedance dicts from the sweep.
        state: Server state with active PyNEC context.
        z0: Reference impedance for SWR calculation.

    Returns:
        Dict with estimated resonance data, or None if not needed/possible.
    """
    # Determine if min SWR is at an edge
    first = impedance_entries[0]
    last = impedance_entries[-1]

    # Find which entry has the minimum SWR
    min_entry = min(impedance_entries, key=lambda e: e["swr"])
    min_freq = min_entry["frequency_mhz"]

    at_lower_edge = abs(min_freq - first["frequency_mhz"]) < 1e-6
    at_upper_edge = abs(min_freq - last["frequency_mhz"]) < 1e-6

    if not at_lower_edge and not at_upper_edge:
        return None  # Resonance is within the sweep, no approximation needed

    # Determine search direction and starting reactance
    if at_lower_edge:
        edge_freq = first["frequency_mhz"]
        edge_reactance = first["reactance_ohms"]
        # Search lower in frequency
        direction = -1.0
    else:
        edge_freq = last["frequency_mhz"]
        edge_reactance = last["reactance_ohms"]
        # Search higher in frequency
        direction = 1.0

    # Phase 1: Bracket — expand outward until reactance changes sign
    # Start with a step size proportional to the sweep width
    sweep_width = last["frequency_mhz"] - first["frequency_mhz"]
    if sweep_width < 0.001:
        sweep_width = edge_freq * 0.1  # Fallback for single-point or tiny sweeps

    step = sweep_width * 0.5
    bracket_a_freq = edge_freq
    bracket_a_x = edge_reactance
    bracket_b_freq: Optional[float] = None
    bracket_b_x: Optional[float] = None

    max_expansions = 10
    for _ in range(max_expansions):
        probe_freq = bracket_a_freq + direction * step
        # Enforce physical limits
        if probe_freq < 0.01 or probe_freq > 60000.0:
            break

        probe_r, probe_x = _simulate_single_frequency(state, probe_freq)
        if probe_r is None:
            break  # Simulation failed

        # Check for sign change in reactance
        if bracket_a_x * probe_x <= 0:
            # Bracketed! Sign change between bracket_a and probe
            bracket_b_freq = probe_freq
            bracket_b_x = probe_x
            break
        else:
            # No sign change yet — move further out
            bracket_a_freq = probe_freq
            bracket_a_x = probe_x
            step *= 2.0  # Double the step for exponential expansion

    if bracket_b_freq is None:
        return None  # Could not bracket a resonance

    # Ensure bracket_a < bracket_b in frequency for bisection
    if bracket_a_freq > bracket_b_freq:
        bracket_a_freq, bracket_b_freq = bracket_b_freq, bracket_a_freq
        bracket_a_x, bracket_b_x = bracket_b_x, bracket_a_x

    # Phase 2: Bisect to find reactance zero-crossing
    tolerance_mhz = 0.001  # 1 kHz precision
    max_bisections = 15
    iterations_used = 0

    lo_freq, lo_x = bracket_a_freq, bracket_a_x
    hi_freq, hi_x = bracket_b_freq, bracket_b_x

    for _ in range(max_bisections):
        if (hi_freq - lo_freq) < tolerance_mhz:
            break

        mid_freq = (lo_freq + hi_freq) / 2.0
        mid_r, mid_x = _simulate_single_frequency(state, mid_freq)
        iterations_used += 1

        if mid_r is None:
            break  # Simulation failed

        if lo_x * mid_x <= 0:
            # Zero crossing is in [lo, mid]
            hi_freq = mid_freq
            hi_x = mid_x
        else:
            # Zero crossing is in [mid, hi]
            lo_freq = mid_freq
            lo_x = mid_x

    # The resonant frequency is the midpoint of the final interval
    resonant_freq = (lo_freq + hi_freq) / 2.0

    # Get final impedance at the resonant frequency
    res_r, res_x = _simulate_single_frequency(state, resonant_freq)
    iterations_used += 1

    if res_r is None:
        # Use last known good midpoint
        res_r = 0.0
        res_x = 0.0

    swr_at_resonance = _calculate_swr(res_r, res_x, z0)

    return {
        "frequency_mhz": round(resonant_freq, 4),
        "resistance_ohms": round(res_r, 2),
        "reactance_ohms": round(res_x, 2),
        "swr": round(swr_at_resonance, 3),
        "iterations": iterations_used,
        "search_direction": "below" if direction < 0 else "above",
    }


def _simulate_single_frequency(
    state: ServerState, frequency_mhz: float
) -> tuple[Optional[float], Optional[float]]:
    """Run a single-frequency simulation on the existing context.

    Adds an fr_card + rp_card pair and extracts impedance. Updates
    state.rp_call_count but does NOT modify state.simulation_results.

    Args:
        state: Server state with active PyNEC context.
        frequency_mhz: Frequency to simulate at.

    Returns:
        Tuple of (resistance, reactance) in ohms, or (None, None) on failure.
    """
    try:
        context = state.context
        context.fr_card(0, 1, frequency_mhz, 0)
        context.rp_card(0, 1, 1, 0, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

        result_idx = state.rp_call_count
        state.rp_call_count += 1

        ipt = context.get_input_parameters(result_idx)
        z = ipt.get_impedance()
        if hasattr(z, '__len__') and len(z) > 0:
            r = z[0].real
            x = z[0].imag
        else:
            r = complex(z).real
            x = complex(z).imag

        return (r, x)
    except Exception:
        return (None, None)


def _compute_beamwidth_from_cut(
    angles_deg: List[float], gains_dbi: List[float], threshold_db: float = 3.0
) -> Optional[float]:
    """Compute -3dB (or custom threshold) beamwidth from a plane cut.

    Finds the angular width where gain is within threshold_db of peak.
    Returns None if the cut has insufficient data or the beam is not resolved.

    Args:
        angles_deg: Sorted list of angles in degrees.
        gains_dbi: Corresponding gain values in dBi.
        threshold_db: Gain drop in dB from peak to define beam edges.

    Returns:
        Beamwidth in degrees, or None if not computable.
    """
    if len(angles_deg) < 3 or len(gains_dbi) < 3:
        return None

    peak_gain = max(gains_dbi)
    cutoff = peak_gain - threshold_db

    # Find contiguous region above cutoff containing the peak
    peak_idx = gains_dbi.index(peak_gain)

    # Search left from peak
    left_angle = angles_deg[0]
    for i in range(peak_idx, 0, -1):
        if gains_dbi[i - 1] < cutoff <= gains_dbi[i]:
            # Linear interpolation
            frac = (cutoff - gains_dbi[i - 1]) / (gains_dbi[i] - gains_dbi[i - 1])
            left_angle = angles_deg[i - 1] + frac * (angles_deg[i] - angles_deg[i - 1])
            break

    # Search right from peak
    right_angle = angles_deg[-1]
    for i in range(peak_idx, len(gains_dbi) - 1):
        if gains_dbi[i + 1] < cutoff <= gains_dbi[i]:
            # Linear interpolation
            frac = (cutoff - gains_dbi[i + 1]) / (gains_dbi[i] - gains_dbi[i + 1])
            right_angle = angles_deg[i + 1] - frac * (angles_deg[i + 1] - angles_deg[i])
            break

    beamwidth = right_angle - left_angle
    if beamwidth <= 0:
        return None
    return round(beamwidth, 2)


def _compute_bandwidth(
    impedance_entries: List[dict], target_swr: float
) -> Optional[dict]:
    """Compute bandwidth where SWR is below target via linear interpolation.

    Conditions for inclusion:
    - At least two frequencies have SWR <= target_swr
    - SWR exceeds target_swr at both a lower and upper frequency in the range

    Returns dict with lower_mhz and upper_mhz, or None if conditions not met.
    """
    if len(impedance_entries) < 3:
        return None

    # Check at least two frequencies have SWR <= target
    below_target = [e for e in impedance_entries if e["swr"] <= target_swr]
    if len(below_target) < 2:
        return None

    # Find lower crossing: first transition from above to below target
    lower_mhz: Optional[float] = None
    upper_mhz: Optional[float] = None

    # Scan for lower boundary: need SWR > target before SWR <= target
    for i in range(1, len(impedance_entries)):
        prev = impedance_entries[i - 1]
        curr = impedance_entries[i]
        if prev["swr"] > target_swr and curr["swr"] <= target_swr:
            lower_mhz = _interpolate_swr_crossing(
                prev["frequency_mhz"], prev["swr"],
                curr["frequency_mhz"], curr["swr"],
                target_swr,
            )
            break

    # Scan for upper boundary: last transition from below to above target
    for i in range(len(impedance_entries) - 1, 0, -1):
        prev = impedance_entries[i - 1]
        curr = impedance_entries[i]
        if prev["swr"] <= target_swr and curr["swr"] > target_swr:
            upper_mhz = _interpolate_swr_crossing(
                prev["frequency_mhz"], prev["swr"],
                curr["frequency_mhz"], curr["swr"],
                target_swr,
            )
            break

    # Both crossings must be found
    if lower_mhz is None or upper_mhz is None:
        return None

    if lower_mhz >= upper_mhz:
        return None

    return {
        "lower_mhz": lower_mhz,
        "upper_mhz": upper_mhz,
    }


# =============================================================================
# Task 6.1: Save model
# Requirements: 1.1, 1.8, 3.1, 3.7, 8.1, 8.3, 8.4, 8.7, 8.8
# =============================================================================


def save_model(validated_input: SaveModelInput, state: ServerState) -> dict:
    """Save the current antenna model in native JSON or NEC card deck format.

    For native format: resolves metadata (explicit param > state > error),
    delegates to serialize_native(), stores metadata in state, returns content.
    For NEC format: delegates to format_nec_deck(), returns content.

    Args:
        validated_input: Validated save parameters (format, metadata, comments).
        state: Server state containing the current model and results.

    Returns:
        A success_response with serialized content, or an error_response.
    """
    # Belt-and-suspenders: check model exists
    if not state.has_model():
        return error_response("No antenna model exists")

    if validated_input.format == "native":
        # Resolve metadata: explicit param > state.native_metadata > error
        metadata = validated_input.metadata
        if metadata is None:
            if state.native_metadata is not None:
                # Reconstruct NativeMetadataInput from stored dict
                metadata = NativeMetadataInput(**state.native_metadata)
            else:
                return error_response(
                    "Metadata required: no metadata provided and none stored in state"
                )

        # Serialize
        content = serialize_native(
            state.model_input, metadata, state.simulation_results
        )

        # Store metadata in state for future saves
        state.native_metadata = {
            "name": metadata.name,
            "description": metadata.description,
            "tags": list(metadata.tags),
        }

        return success_response({"content": content})

    elif validated_input.format == "nec":
        # NEC format
        content = format_nec_deck(
            state.model_input, state.simulation_results, validated_input.comments
        )
        return success_response({"content": content})

    # Should not be reachable due to Pydantic validation
    return error_response(f"Unsupported format: {validated_input.format}")


# =============================================================================
# Task 6.2: Load model
# Requirements: 1.1, 1.8, 3.1, 3.7, 8.1, 8.5, 8.6, 8.7, 8.8
# =============================================================================


def load_model(validated_input: LoadModelInput, state: ServerState) -> dict:
    """Load an antenna model from native JSON or NEC format.

    Atomic state replacement: only modifies state after ALL validation passes.
    On any error, state is preserved unchanged.

    Args:
        validated_input: Validated load parameters (format and content string).
        state: Server state to load the model into.

    Returns:
        A success_response with model summary, or an error_response on failure.
    """
    if validated_input.format == "native":
        # Step 1: Parse and validate the document
        try:
            document = deserialize_native(validated_input.content)
        except NativeFormatError as e:
            if e.is_json_error:
                return error_response(f"JSON parsing error: {e.message}")
            return error_response(e.message)

        # Step 2: Rebuild PyNEC context using same logic as create_model
        model_input = document.model_input
        result = create_model(model_input, state)  # This replaces the model
        if not result.get("success"):
            return result

        # Step 3: Restore simulation results if present
        if document.simulation is not None:
            state.simulation_results = document.simulation

        # Step 4: Store metadata in state
        state.native_metadata = document.metadata
        state.comments = None  # Native load clears NEC comments

        # Build response metadata
        response_data = {
            "message": "Model loaded successfully.",
            "wire_count": len(model_input.wires),
            "source_count": len(model_input.sources),
            "load_count": len(model_input.loads) if model_input.loads else 0,
            "ground_type": model_input.ground.type if model_input.ground else "free_space",
            "total_segments": sum(w.segments for w in model_input.wires),
            "metadata": document.metadata,
        }
        return success_response(response_data)

    elif validated_input.format == "nec":
        # Step 1: Parse the NEC card deck
        try:
            parsed = parse_nec_deck(validated_input.content)
        except NecParseError as e:
            return error_response(f"NEC parsing errors: {e.errors}")

        # Step 2: Build CreateAntennaModelInput from parsed data
        model_input = CreateAntennaModelInput(
            wires=parsed.wires,
            sources=parsed.sources,
            loads=parsed.loads if parsed.loads else None,
            ground=parsed.ground,
        )

        # Step 3: Rebuild PyNEC context
        result = create_model(model_input, state)
        if not result.get("success"):
            return result

        # Step 4: Clear simulation results (NEC import doesn't have them)
        state.simulation_results = None

        # Step 5: Store comments
        state.comments = parsed.comments if parsed.comments else None
        state.native_metadata = None  # NEC load clears native metadata

        # Build response
        response_data = {
            "message": "Model loaded successfully.",
            "wire_count": len(model_input.wires),
            "source_count": len(model_input.sources),
            "load_count": len(model_input.loads) if model_input.loads else 0,
            "ground_type": model_input.ground.type if model_input.ground else "free_space",
            "total_segments": sum(w.segments for w in model_input.wires),
        }
        return success_response(response_data)

    # Should not be reachable due to Pydantic validation
    return error_response(f"Unsupported format: {validated_input.format}")


# =============================================================================
# Task 9.1: Optimizer orchestration
# Requirements: 6.1, 6.3, 6.7, 6.8, 6.9, 6.10, 6.12, 6.13, 6.14
# =============================================================================


def _modify_wire_property(
    model_input: CreateAntennaModelInput,
    wire_index: int,
    prop: str,
    value: float,
) -> CreateAntennaModelInput:
    """Create a copy of model_input with one wire property modified.

    For 'length': scales the wire symmetrically around its midpoint so
    that the total wire length equals `value`.
    For 'height': sets both z1 and z2 so the wire's midpoint Z is at `value`
    (preserving the vertical extent).
    For direct coordinates (x1, y1, z1, x2, y2, z2): sets the coordinate directly.

    Args:
        model_input: The current antenna model input definition.
        wire_index: Index of the wire to modify.
        prop: Property name to modify.
        value: New value for the property.

    Returns:
        A new CreateAntennaModelInput with the wire property modified.
    """
    # Deep copy to avoid mutating the original
    new_input = model_input.model_copy(deep=True)
    wire = new_input.wires[wire_index]

    if prop == "length":
        # Scale wire endpoints symmetrically around midpoint
        mx = (wire.x1 + wire.x2) / 2.0
        my = (wire.y1 + wire.y2) / 2.0
        mz = (wire.z1 + wire.z2) / 2.0
        # Current direction vector
        dx = wire.x2 - wire.x1
        dy = wire.y2 - wire.y1
        dz = wire.z2 - wire.z1
        current_length = math.sqrt(dx * dx + dy * dy + dz * dz)
        if current_length == 0:
            # Degenerate wire — cannot scale, set along X axis
            wire.x1 = mx - value / 2.0
            wire.x2 = mx + value / 2.0
        else:
            # Unit direction vector
            ux = dx / current_length
            uy = dy / current_length
            uz = dz / current_length
            half = value / 2.0
            wire.x1 = mx - ux * half
            wire.y1 = my - uy * half
            wire.z1 = mz - uz * half
            wire.x2 = mx + ux * half
            wire.y2 = my + uy * half
            wire.z2 = mz + uz * half
    elif prop == "height":
        # Shift both endpoints vertically so the midpoint Z equals value
        current_mid_z = (wire.z1 + wire.z2) / 2.0
        dz = value - current_mid_z
        wire.z1 += dz
        wire.z2 += dz
    else:
        # Direct coordinate assignment: x1, y1, z1, x2, y2, z2
        setattr(wire, prop, value)

    return new_input


def _rebuild_context_and_simulate(
    model_input: CreateAntennaModelInput,
    frequency_mhz: float,
    state: ServerState,
) -> None:
    """Rebuild a PyNEC context from model_input and simulate at one frequency.

    Replaces the state's context and simulation results. Raises on failure.

    Args:
        model_input: Validated antenna model definition.
        frequency_mhz: Single frequency at which to run the simulation.
        state: Server state to update.

    Raises:
        RuntimeError: If PyNEC is unavailable or model/simulation fails.
    """
    if not PYNEC_AVAILABLE:
        raise RuntimeError("PyNEC is not installed.")

    # Rebuild context from scratch (same logic as create_model but inline
    # to avoid the response envelope overhead)
    context = PyNEC.nec_context()
    geo = context.get_geometry()

    for i, wire in enumerate(model_input.wires):
        tag = i + 1
        geo.wire(
            tag,
            wire.segments,
            wire.x1, wire.y1, wire.z1,
            wire.x2, wire.y2, wire.z2,
            wire.radius,
            1.0,
            1.0,
        )

    ground = model_input.ground
    ground_type = ground.type if ground else "free_space"
    ground_flag = 0 if ground_type == "free_space" else 1
    context.geometry_complete(ground_flag)

    if ground_type == "free_space":
        context.gn_card(-1, 0, 0, 0, 0, 0, 0, 0)
    elif ground_type == "perfect":
        context.gn_card(1, 0, 0, 0, 0, 0, 0, 0)
    elif ground_type == "real":
        context.gn_card(
            2, 0,
            ground.dielectric_constant,
            ground.conductivity,
            0, 0, 0, 0,
        )

    for source in model_input.sources:
        wire_tag = source.wire_index + 1
        context.ex_card(
            0,
            wire_tag,
            source.segment_index,
            0,
            source.voltage_real,
            source.voltage_imag,
            0.0, 0.0, 0.0, 0.0,
        )

    if model_input.loads:
        for load in model_input.loads:
            wire_tag = load.wire_index + 1
            context.ld_card(
                0,
                wire_tag,
                load.segment_index,
                load.segment_index,
                load.resistance,
                load.inductance,
                load.capacitance,
            )

    # Run simulation at the single frequency
    context.fr_card(0, 1, frequency_mhz, 0)
    context.rp_card(0, 1, 1, 0, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    # Extract impedance
    ipt = context.get_input_parameters(0)
    z = ipt.get_impedance()
    if hasattr(z, '__len__') and len(z) > 0:
        r = z[0].real
        x = z[0].imag
    else:
        r = complex(z).real
        x = complex(z).imag

    # Store updated state
    state.context = context
    state.rp_call_count = 1
    state.model_input = model_input

    impedance_data = [ImpedancePoint(
        frequency_mhz=frequency_mhz,
        resistance_ohms=r,
        reactance_ohms=x,
    )]
    state.simulation_results = SimulationResults(
        frequencies_mhz=[frequency_mhz],
        impedance_data=impedance_data,
        has_radiation_pattern=False,
        radiation_patterns={},
    )


def _get_swr_from_state(state: ServerState, frequency_mhz: float, ref_z: float = 50.0) -> float:
    """Extract SWR at the given frequency from state's simulation results."""
    results = state.simulation_results
    for pt in results.impedance_data:
        if abs(pt.frequency_mhz - frequency_mhz) < 1e-6:
            return _calculate_swr(pt.resistance_ohms, pt.reactance_ohms, ref_z)
    raise RuntimeError(f"No impedance data at {frequency_mhz} MHz")


def _get_impedance_from_state(state: ServerState, frequency_mhz: float) -> tuple:
    """Extract (resistance, reactance) at the given frequency from state."""
    results = state.simulation_results
    for pt in results.impedance_data:
        if abs(pt.frequency_mhz - frequency_mhz) < 1e-6:
            return (pt.resistance_ohms, pt.reactance_ohms)
    raise RuntimeError(f"No impedance data at {frequency_mhz} MHz")


def _get_max_gain_from_state(state: ServerState, frequency_mhz: float) -> float:
    """Get maximum gain (dBi) at the given frequency from radiation pattern data.

    For gain optimization, we need to run get_radiation_pattern to have pattern
    data. During optimizer iterations, we run a minimal radiation pattern
    computation to get the max gain.

    Uses get_gain_tot() to retrieve the full n_theta × n_phi gain array,
    ensuring all phi values are considered (not just phi=0 as get_gain() does).
    """
    # Run a radiation pattern computation on the current context
    context = state.context
    # We need an rp_card call to get gain data
    # Use a coarse 10-degree resolution for speed during optimization
    n_theta = 19  # 0 to 180 step 10
    n_phi = 37    # 0 to 360 step 10

    context.fr_card(0, 1, frequency_mhz, 0)
    context.rp_card(
        0,        # normal mode
        n_theta,  # number of theta angles
        n_phi,    # number of phi angles
        0, 0, 0, 0,
        0.0,      # theta start
        0.0,      # phi start
        10.0,     # theta increment
        10.0,     # phi increment
        0.0, 0.0,
    )

    rp_idx = state.rp_call_count
    state.rp_call_count += 1

    rp = context.get_radiation_pattern(rp_idx)
    # Use get_gain_tot() for the full n_theta × n_phi flat array.
    # get_gain() only returns n_theta values at phi=0, which misses
    # maxima at non-zero phi angles.
    gains_tot = rp.get_gain_tot()

    max_gain = -999.0
    for val in gains_tot:
        if val > max_gain:
            max_gain = float(val)

    return max_gain


def _make_swr_objective(
    original_model_input: CreateAntennaModelInput,
    state: ServerState,
    wire_index: int,
    prop: str,
    frequency_mhz: float,
) -> Callable[[float], float]:
    """Create an objective function for min_swr optimization.

    Returns a function that modifies the wire, rebuilds the model, simulates,
    and returns the SWR value. On failure, returns the penalty value 999.0.
    """
    def objective(param_value: float) -> float:
        modified_input = _modify_wire_property(
            original_model_input, wire_index, prop, param_value
        )
        _rebuild_context_and_simulate(modified_input, frequency_mhz, state)
        return _get_swr_from_state(state, frequency_mhz)

    return objective


def _make_gain_objective(
    original_model_input: CreateAntennaModelInput,
    state: ServerState,
    wire_index: int,
    prop: str,
    frequency_mhz: float,
) -> Callable[[float], float]:
    """Create an objective function for max_gain optimization.

    Returns a function that modifies the wire, rebuilds the model, simulates,
    and returns the negated gain (since golden_section_search minimizes).
    On failure, returns the penalty value 999.0 (which represents very bad
    since we're minimizing the negated gain).
    """
    def objective(param_value: float) -> float:
        modified_input = _modify_wire_property(
            original_model_input, wire_index, prop, param_value
        )
        _rebuild_context_and_simulate(modified_input, frequency_mhz, state)
        gain = _get_max_gain_from_state(state, frequency_mhz)
        return -gain  # Negate: golden_section_search minimizes

    return objective


def _make_impedance_objective(
    original_model_input: CreateAntennaModelInput,
    state: ServerState,
    wire_index: int,
    prop: str,
    frequency_mhz: float,
    target_real: float,
    target_imag: float,
) -> Callable[[float], float]:
    """Create an objective function for target_impedance optimization.

    Returns a function that modifies the wire, rebuilds the model, simulates,
    and returns the Euclidean distance between actual and target impedance.
    On failure, returns the penalty value 999999.0.
    """
    def objective(param_value: float) -> float:
        modified_input = _modify_wire_property(
            original_model_input, wire_index, prop, param_value
        )
        _rebuild_context_and_simulate(modified_input, frequency_mhz, state)
        r, x = _get_impedance_from_state(state, frequency_mhz)
        return math.sqrt((r - target_real) ** 2 + (x - target_imag) ** 2)

    return objective


def optimize_antenna(validated_input: OptimizeAntennaInput, state: ServerState, progress_callback=None, cancel_event=None) -> dict:
    """Orchestrate single-parameter antenna optimization.

    Validates preconditions, builds the appropriate objective function,
    runs golden section search, restores the model to optimal state,
    and computes goal satisfaction.

    Args:
        validated_input: Validated optimization input parameters.
        state: Server state containing the current antenna model.
        progress_callback: Optional callback invoked after each iteration
            with optimization progress data (iteration, max_iterations,
            current_best_value, current_parameter_value, convergence_gap).
        cancel_event: Optional threading.Event — when set, stops the optimizer
            after the current iteration and returns best result with early_stopped=True.

    Returns:
        A success_response with optimization results, or error_response on failure.
    """
    # Precondition: model must exist
    if not state.has_model():
        return error_response(
            "No antenna model exists. Call create_antenna_model first."
        )

    if not PYNEC_AVAILABLE:
        return error_response("PyNEC is not installed. Cannot run optimization.")

    # Validate wire_index is in range
    model_input = state.model_input
    if model_input is None:
        return error_response(
            "No model input available. The model must be created via "
            "create_antenna_model (not loaded from an incomplete source)."
        )

    wire_count = len(model_input.wires)
    wire_index = validated_input.parameter.wire_index
    if wire_index >= wire_count:
        return error_response(
            f"wire_index {wire_index} is out of range. "
            f"Valid range is 0 to {wire_count - 1} "
            f"({wire_count} wire{'s' if wire_count != 1 else ''} in model)."
        )

    prop = validated_input.parameter.property
    bounds = validated_input.parameter.bounds
    a, b = bounds[0], bounds[1]
    frequency_mhz = validated_input.target.frequency_mhz
    metric = validated_input.target.metric
    tolerance = validated_input.tolerance
    max_iterations = validated_input.max_iterations

    # Determine penalty value based on metric
    if metric == "min_swr":
        penalty_value = 999.0
    elif metric == "max_gain":
        penalty_value = 999.0  # High value when minimizing negated gain
    elif metric == "target_impedance":
        penalty_value = 999999.0
    else:
        return error_response(f"Unknown metric: {metric}")

    # Build the objective function
    # Keep a reference to the original model input for rebuilding
    original_model_input = model_input.model_copy(deep=True)

    if metric == "min_swr":
        objective = _make_swr_objective(
            original_model_input, state, wire_index, prop, frequency_mhz
        )
    elif metric == "max_gain":
        objective = _make_gain_objective(
            original_model_input, state, wire_index, prop, frequency_mhz
        )
    elif metric == "target_impedance":
        target_real = validated_input.target.target_real
        target_imag = validated_input.target.target_imag
        objective = _make_impedance_objective(
            original_model_input, state, wire_index, prop, frequency_mhz,
            target_real, target_imag,
        )

    # Run the optimizer
    result = golden_section_search(
        objective=objective,
        a=a,
        b=b,
        tolerance=tolerance,
        max_iterations=max_iterations,
        penalty_value=penalty_value,
        progress_callback=progress_callback,
        cancel_event=cancel_event,
    )

    # Check if all simulations failed (structured check via optimizer tracking)
    if result.all_failed:
        return error_response(
            "Optimization could not be performed: all simulation evaluations "
            "failed within the specified bounds. No valid results were obtained."
        )

    # Restore model to optimal state (required for success per Requirement 6.13)
    try:
        optimal_input = _modify_wire_property(
            original_model_input, wire_index, prop, result.optimal_value
        )
        _rebuild_context_and_simulate(optimal_input, frequency_mhz, state)
    except Exception as e:
        # If final rebuild fails, the model cannot be left in optimal state.
        # This violates Requirement 6.13, so we must report failure.
        return error_response(
            f"Optimization found optimal value {result.optimal_value:.6f}m "
            f"but failed to restore model to that state: {e}"
        )

    # Compute the achieved metric (un-negate for gain)
    achieved_metric = result.achieved_metric
    if metric == "max_gain":
        achieved_metric = -achieved_metric  # Un-negate: return actual gain in dBi

    # Compute goal_satisfied
    threshold = validated_input.target.threshold
    goal_satisfied: Optional[bool] = None
    if threshold is not None:
        if metric == "min_swr":
            goal_satisfied = achieved_metric <= threshold
        elif metric == "max_gain":
            goal_satisfied = achieved_metric >= threshold
        elif metric == "target_impedance":
            goal_satisfied = achieved_metric <= threshold

    # Build response
    response_data: dict = {
        "optimal_value": result.optimal_value,
        "achieved_metric": achieved_metric,
        "iterations": result.iterations,
        "converged": result.converged,
        "early_stopped": result.early_stopped,
        "goal_satisfied": goal_satisfied,
    }
    if result.warnings:
        response_data["warnings"] = result.warnings

    return success_response(response_data)
