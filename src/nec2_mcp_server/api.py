"""Python library API for NEC2 antenna simulation."""
from __future__ import annotations

from typing import List, Literal, Optional, Tuple, Union

import pydantic


def _compute_swr(resistance: float, reactance: float, z0: float) -> float:
    """Compute SWR from impedance values and reference impedance."""
    z = complex(resistance, reactance)
    denom = abs(z + z0)
    gamma = abs((z - z0) / denom) if denom > 0 else 1.0
    if gamma >= 1.0:
        return float('inf')
    return (1 + gamma) / (1 - gamma)


from .exceptions import ModelError, SimulationError, ValidationError
from .results import (
    BeamwidthResult,
    ImpedancePoint,
    ImpedanceResult,
    ModelInfo,
    OptimizationResult,
    PatternPoint,
    PatternResult,
    PlaneBeamwidth,
    SimulationResult,
)
from .state import ServerState
from . import model_manager
from .models import (
    CreateAntennaModelInput,
    FrequencySpec,
    GetBeamwidthInput,
    GetImpedanceInput,
    GetRadiationPatternInput,
    LoadModelInput,
    NativeMetadataInput,
    OptimizeAntennaInput,
    OptimizeAntennaParameterSpec,
    OptimizeAntennaTargetSpec,
    PlotImpedanceInput,
    PlotRadiationPatternInput,
    SaveModelInput,
)
from .renderers import get_renderer


class Simulator:
    """High-level Python API for NEC2 antenna simulation.

    Each instance owns its own ServerState — multiple Simulators
    can coexist without interfering with each other or with the
    MCP server's module-level state.

    Not thread-safe: callers must protect concurrent access externally.
    """

    def __init__(self) -> None:
        self._state = ServerState()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _raise_for_response(self, response: dict) -> None:
        """Classify a failed model_manager response and raise the appropriate exception.

        Error classification:
        - Validation-related messages → ValidationError
        - Solver/simulation failures → SimulationError
        - Any other failure → SimulationError (catch-all)
        """
        msg = response.get("error", "Unknown error")

        # Validation errors
        if "Metadata required" in msg:
            raise ValidationError(msg)
        if "wire_index" in msg and "out of range" in msg:
            raise ValidationError(msg)
        if "Unknown metric" in msg:
            raise ValidationError(msg)
        if "target_real is required" in msg or "target_imag is required" in msg:
            raise ValidationError(msg)
        if "Content exceeds maximum size" in msg:
            raise ValidationError(msg)
        if "Invalid NEC format" in msg or "parsing error" in msg:
            raise ValidationError(msg)

        # Simulation errors
        if "NEC2 solver error:" in msg:
            raise SimulationError(msg)
        if "all simulation evaluations failed" in msg:
            raise SimulationError(msg)
        if "failed to restore model" in msg:
            raise SimulationError(msg)

        # Catch-all: treat as simulation error
        raise SimulationError(msg)

    def _find_pattern_frequency(self, radiation_patterns: dict, target_freq: float):
        """Find a matching frequency key using 1 kHz tolerance."""
        for key in radiation_patterns:
            if abs(key - target_freq) < 1e-3:
                return key
        return None

    def _extract_e_plane_cut(self, pattern_data) -> tuple:
        """Extract E-plane cut (elevation sweep at azimuth of max gain)."""
        target_azimuth = pattern_data.max_gain_azimuth_deg
        points = []
        for pt in pattern_data.points:
            if abs(pt.azimuth_deg - target_azimuth) < 0.01:
                points.append((pt.elevation_deg, pt.gain_dbi))
        if len(points) < 3:
            raise ValueError(
                f"Insufficient E-plane data: found {len(points)} points at "
                f"azimuth {target_azimuth:.1f}°. At least 3 points required."
            )
        points.sort(key=lambda p: p[0])
        angles = [p[0] for p in points]
        gains = [p[1] for p in points]
        return angles, gains

    def _extract_h_plane_cut(self, pattern_data) -> tuple:
        """Extract H-plane cut (azimuth sweep at elevation of max gain)."""
        target_elevation = pattern_data.max_gain_elevation_deg
        points = []
        for pt in pattern_data.points:
            if abs(pt.elevation_deg - target_elevation) < 0.01:
                points.append((pt.azimuth_deg, pt.gain_dbi))
        if len(points) < 3:
            raise ValueError(
                f"Insufficient H-plane data: found {len(points)} points at "
                f"elevation {target_elevation:.1f}°. At least 3 points required."
            )
        points.sort(key=lambda p: p[0])
        angles = [p[0] for p in points]
        gains = [p[1] for p in points]
        return angles, gains

    # ------------------------------------------------------------------
    # Model creation / loading / saving
    # ------------------------------------------------------------------

    def create_model(
        self,
        wires: List[dict],
        sources: List[dict],
        loads: Optional[List[dict]] = None,
        ground: Optional[dict] = None,
    ) -> ModelInfo:
        """Create an antenna model from wire/source/load/ground definitions.

        Args:
            wires: List of wire definition dicts (x1, y1, z1, x2, y2, z2, segments, radius).
            sources: List of excitation source dicts (wire_index, segment_index, etc.).
            loads: Optional list of loading element dicts.
            ground: Optional ground model dict (type, conductivity, dielectric_constant).

        Returns:
            ModelInfo with wire_count, source_count, load_count, ground_type, total_segments.

        Raises:
            ValidationError: If input parameters fail validation.
            SimulationError: If the NEC2 solver encounters an error during model creation.
        """
        try:
            validated_input = CreateAntennaModelInput(
                wires=wires,
                sources=sources,
                loads=loads,
                ground=ground,
            )
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        response = model_manager.create_model(validated_input, self._state)

        if not response.get("success"):
            self._raise_for_response(response)

        data = response["data"]
        return ModelInfo(
            wire_count=data["wire_count"],
            source_count=data["source_count"],
            load_count=data["load_count"],
            ground_type=data["ground_type"],
            total_segments=data["total_segments"],
        )

    def load_model(
        self,
        format: Literal["native", "nec"],
        content: str,
    ) -> ModelInfo:
        """Load an antenna model from a native JSON or NEC card deck string.

        Args:
            format: The format of the content ("native" or "nec").
            content: The serialized model string to parse.

        Returns:
            ModelInfo with wire_count, source_count, load_count, ground_type, total_segments.

        Raises:
            ValidationError: If content is too large, format is invalid, or parsing fails.
            SimulationError: If restoring the model fails internally.
        """
        # Pre-check content size before constructing the Pydantic model
        max_size = 5_000_000 if format == "native" else 1_000_000
        if len(content) > max_size:
            raise ValidationError(
                f"Content exceeds maximum size: {len(content)} characters "
                f"(limit: {max_size} for {format} format)"
            )

        try:
            validated_input = LoadModelInput(format=format, content=content)
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        response = model_manager.load_model(validated_input, self._state)

        if not response.get("success"):
            self._raise_for_response(response)

        data = response["data"]
        return ModelInfo(
            wire_count=data["wire_count"],
            source_count=data["source_count"],
            load_count=data["load_count"],
            ground_type=data["ground_type"],
            total_segments=data["total_segments"],
        )

    def save_model(
        self,
        format: Literal["native", "nec"],
        *,
        metadata: Optional[dict] = None,
        comments: Optional[List[str]] = None,
    ) -> str:
        """Save the current antenna model in native JSON or NEC card deck format.

        Args:
            format: Output format ("native" or "nec").
            metadata: Dict with name, description, tags (required for first native save
                      unless metadata was loaded from a previous native load).
            comments: Optional list of comment strings for NEC format (max 20, each max 76 chars).

        Returns:
            The serialized model as a string.

        Raises:
            ModelError: If no model exists.
            ValidationError: If metadata is missing when required, or parameters are invalid.
        """
        # Pre-check: model must exist
        if not self._state.has_model():
            raise ModelError("No antenna model exists. Call create_model or load_model first.")

        # Build metadata input from dict if provided
        metadata_input: Optional[NativeMetadataInput] = None
        if metadata is not None:
            try:
                metadata_input = NativeMetadataInput(**metadata)
            except pydantic.ValidationError as e:
                raise ValidationError(str(e)) from e

        try:
            validated_input = SaveModelInput(
                format=format,
                metadata=metadata_input,
                comments=comments,
            )
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        response = model_manager.save_model(validated_input, self._state)

        if not response.get("success"):
            self._raise_for_response(response)

        return response["data"]["content"]

    # ------------------------------------------------------------------
    # Simulation (stubs — implemented in later tasks)
    # ------------------------------------------------------------------

    def run_simulation(
        self,
        *,
        frequency_mhz: Optional[float] = None,
        frequencies_mhz: Optional[List[float]] = None,
        sweep: Optional[dict] = None,
    ) -> SimulationResult:
        """Run NEC2 simulation at specified frequencies.

        Exactly one of frequency_mhz, frequencies_mhz, or sweep must be provided.

        Args:
            frequency_mhz: A single frequency in MHz.
            frequencies_mhz: A list of frequencies in MHz.
            sweep: A dict with start_mhz, stop_mhz, step_mhz.

        Returns:
            SimulationResult with frequency_count, frequencies_mhz, and impedance data.

        Raises:
            ModelError: If no model exists.
            ValidationError: If frequency parameters are invalid.
            SimulationError: If the NEC2 solver encounters an error.
        """
        # 1. Pre-check: model must exist
        if not self._state.has_model():
            raise ModelError("No antenna model exists. Call create_model or load_model first.")

        # 2. Build frequency spec kwargs (adapter: rename public params to internal names)
        spec_kwargs: dict = {}
        if frequency_mhz is not None:
            spec_kwargs["single_mhz"] = frequency_mhz
        if frequencies_mhz is not None:
            spec_kwargs["list_mhz"] = frequencies_mhz
        if sweep is not None:
            spec_kwargs["sweep"] = sweep

        # 3. Validate via FrequencySpec (catches mutual exclusion, positive values, etc.)
        try:
            freq_spec = FrequencySpec(**spec_kwargs)
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        # 4. Delegate to model_manager
        response = model_manager.run_simulation(freq_spec, self._state)

        # 5. Check response
        if not response.get("success"):
            self._raise_for_response(response)

        # 6. Construct result
        data = response["data"]
        impedance_points = [
            ImpedancePoint(
                frequency_mhz=pt["frequency_mhz"],
                resistance_ohms=pt["resistance_ohms"],
                reactance_ohms=pt["reactance_ohms"],
                swr=_compute_swr(pt["resistance_ohms"], pt["reactance_ohms"], 50.0),
            )
            for pt in data["impedance"]
        ]
        return SimulationResult(
            frequency_count=data["frequency_count"],
            frequencies_mhz=data["frequencies_mhz"],
            impedance=impedance_points,
        )

    # ------------------------------------------------------------------
    # Result retrieval (stubs — implemented in later tasks)
    # ------------------------------------------------------------------

    def get_impedance(
        self,
        reference_impedance: float = 50.0,
    ) -> ImpedanceResult:
        """Retrieve impedance and SWR data from the last simulation.

        Args:
            reference_impedance: Reference impedance in ohms for SWR calculation (default 50.0).

        Returns:
            ImpedanceResult with impedance points, min SWR, and bandwidth info.

        Raises:
            ModelError: If no simulation results are available.
            ValidationError: If reference_impedance is non-positive.
        """
        # 1. Pre-check: reference impedance must be positive
        if reference_impedance <= 0:
            raise ValidationError(
                f"reference_impedance must be positive, got {reference_impedance}"
            )

        # 2. Pre-check: simulation results must exist
        if not self._state.has_results():
            raise ModelError("No simulation results available. Call run_simulation first.")

        # 3. Validate via GetImpedanceInput
        try:
            validated_input = GetImpedanceInput(reference_impedance=reference_impedance)
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        # 4. Delegate
        response = model_manager.get_impedance(validated_input, self._state)

        # 5. Check response
        if not response.get("success"):
            self._raise_for_response(response)

        # 6. Construct result
        data = response["data"]
        impedance_points = [
            ImpedancePoint(
                frequency_mhz=pt["frequency_mhz"],
                resistance_ohms=pt["resistance_ohms"],
                reactance_ohms=pt["reactance_ohms"],
                swr=pt["swr"],
            )
            for pt in data["impedance"]
        ]

        min_swr_data = data["min_swr"]

        # Parse bandwidth (optional)
        bandwidth = None
        if "bandwidth_2to1_swr" in data:
            bw = data["bandwidth_2to1_swr"]
            bandwidth = (bw["lower_mhz"], bw["upper_mhz"])

        return ImpedanceResult(
            reference_impedance_ohms=data["reference_impedance_ohms"],
            impedance_points=impedance_points,
            min_swr=min_swr_data["swr"],
            min_swr_frequency_mhz=min_swr_data["frequency_mhz"],
            bandwidth_2to1_mhz=bandwidth,
        )

    def get_radiation_pattern(
        self,
        *,
        azimuth: Optional[dict] = None,
        elevation: Optional[dict] = None,
        frequency_mhz: Optional[float] = None,
    ) -> PatternResult:
        """Retrieve far-field radiation pattern data.

        Args:
            azimuth: Optional dict with start_deg, stop_deg, step_deg for azimuth range.
            elevation: Optional dict with start_deg, stop_deg, step_deg for elevation range.
            frequency_mhz: Optional frequency to select from multi-frequency results.

        Returns:
            PatternResult with pattern points, max gain, and front-to-back ratio.

        Raises:
            ModelError: If no simulation results or pattern data are available.
            ValidationError: If angular ranges are invalid.
        """
        # 1. Pre-check: simulation results must exist
        if not self._state.has_results():
            raise ModelError("No simulation results available. Call run_simulation first.")

        # 2. Validate via GetRadiationPatternInput
        try:
            validated_input = GetRadiationPatternInput(
                azimuth=azimuth,
                elevation=elevation,
                frequency_mhz=frequency_mhz,
            )
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        # 3. Delegate to model_manager
        response = model_manager.get_radiation_pattern(validated_input, self._state)

        # 4. Check response
        if not response.get("success"):
            self._raise_for_response(response)

        # 5. Construct result
        data = response["data"]
        points = [
            PatternPoint(
                azimuth_deg=pt["phi_deg"],
                elevation_deg=pt["theta_deg"],
                gain_dbi=pt["gain_dbi"],
            )
            for pt in data["pattern"]
        ]

        summary = data["summary"]

        return PatternResult(
            frequency_mhz=data["frequency_mhz"],
            points=points,
            max_gain_dbi=summary["max_gain_dbi"],
            max_gain_azimuth_deg=summary["max_gain_direction"]["phi_deg"],
            max_gain_elevation_deg=summary["max_gain_direction"]["theta_deg"],
            front_to_back_ratio_db=summary.get("front_to_back_ratio_db"),
        )

    def get_beamwidth(
        self,
        *,
        frequency_mhz: Optional[float] = None,
        plane: Literal["E", "H", "both"] = "both",
        threshold_db: float = 3.0,
    ) -> BeamwidthResult:
        """Compute antenna beamwidth from existing radiation pattern data.

        Args:
            frequency_mhz: Frequency to analyze (auto-selects if only one available).
            plane: Which plane(s) to compute ("E", "H", or "both").
            threshold_db: Gain drop in dB from peak that defines beamwidth edges (default 3.0).

        Returns:
            BeamwidthResult with E-plane and/or H-plane beamwidth measurements.

        Raises:
            ModelError: If no radiation pattern data is available.
            ValidationError: If multiple frequencies exist and frequency_mhz is not specified,
                or if plane or threshold_db are invalid.
        """
        from .beamwidth import compute_beamwidth as _compute_beamwidth

        # 0. Validate inputs via Pydantic model
        try:
            validated = GetBeamwidthInput(
                frequency_mhz=frequency_mhz,
                plane=plane,
                threshold_db=threshold_db,
            )
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        # Use validated values
        frequency_mhz = validated.frequency_mhz
        plane = validated.plane
        threshold_db = validated.threshold_db

        # 1. Pre-check: simulation results must exist
        if not self._state.has_results():
            raise ModelError("No simulation results available. Call run_simulation first.")

        results = self._state.simulation_results

        # 2. Frequency auto-selection
        if frequency_mhz is None:
            available = list(results.radiation_patterns.keys())
            if not available:
                raise ModelError(
                    "No radiation pattern data available. "
                    "Call get_radiation_pattern first to generate pattern data."
                )
            if len(available) > 1:
                freq_list = ", ".join(f"{f:.3f}" for f in sorted(available))
                raise ValidationError(
                    f"Multiple frequencies have pattern data. "
                    f"Specify frequency_mhz. Available: {freq_list}"
                )
            frequency_mhz = available[0]

        # 3. Check pattern data exists for frequency
        matched_key = self._find_pattern_frequency(results.radiation_patterns, frequency_mhz)
        if matched_key is None:
            available = list(results.radiation_patterns.keys())
            if not available:
                raise ModelError(
                    "No radiation pattern data available. "
                    "Call get_radiation_pattern first."
                )
            freq_list = ", ".join(f"{f:.3f}" for f in sorted(available))
            raise ModelError(
                f"No radiation pattern data for frequency {frequency_mhz:.3f} MHz. "
                f"Available: {freq_list}"
            )

        pattern_data = results.radiation_patterns[matched_key]

        # 4. Extract planes and compute beamwidth
        e_plane_result = None
        h_plane_result = None

        try:
            if plane in ("E", "both"):
                e_angles, e_gains = self._extract_e_plane_cut(pattern_data)
                bw = _compute_beamwidth(e_angles, e_gains, threshold_db)
                e_plane_result = PlaneBeamwidth(
                    beamwidth_deg=bw.beamwidth_deg,
                    beam_center_deg=bw.peak_angle_deg,
                    directivity_dbi=bw.peak_gain_dbi,
                    warnings=bw.warnings,
                )

            if plane in ("H", "both"):
                h_angles, h_gains = self._extract_h_plane_cut(pattern_data)
                bw = _compute_beamwidth(h_angles, h_gains, threshold_db)
                h_plane_result = PlaneBeamwidth(
                    beamwidth_deg=bw.beamwidth_deg,
                    beam_center_deg=bw.peak_angle_deg,
                    directivity_dbi=bw.peak_gain_dbi,
                    warnings=bw.warnings,
                )
        except ValueError as e:
            raise ModelError(f"Beamwidth computation failed: {e}") from e

        return BeamwidthResult(
            frequency_mhz=matched_key,
            e_plane=e_plane_result,
            h_plane=h_plane_result,
        )

    # ------------------------------------------------------------------
    # Private plotting helpers (duplicated from tools.py to avoid singleton dependency)
    # ------------------------------------------------------------------

    def _compute_swr_values(self, resistances: List[float], reactances: List[float], reference_impedance: float) -> List[float]:
        """Compute SWR values from impedance data."""
        swr_values: List[float] = []
        z0 = reference_impedance
        for r, x in zip(resistances, reactances):
            z = complex(r, x)
            z0_complex = complex(z0, 0)
            denominator = z + z0_complex
            if abs(denominator) < 1e-12:
                swr_values.append(999.0)
                continue
            gamma = (z - z0_complex) / denominator
            gamma_mag = abs(gamma)
            if gamma_mag >= 1.0:
                swr = 999.0
            else:
                swr = (1.0 + gamma_mag) / (1.0 - gamma_mag)
            swr_values.append(swr)
        return swr_values

    def _find_swr_bandwidth_edges(self, frequencies_mhz: List[float], swr_values: List[float], swr_threshold: float) -> Optional[Tuple[float, float]]:
        """Find frequency edges where SWR crosses a threshold."""
        min_swr_idx = swr_values.index(min(swr_values))
        if swr_values[min_swr_idx] >= swr_threshold:
            return None
        # Search left
        lower_freq = None
        for i in range(min_swr_idx, 0, -1):
            if swr_values[i - 1] >= swr_threshold and swr_values[i] < swr_threshold:
                frac = (swr_threshold - swr_values[i - 1]) / (swr_values[i] - swr_values[i - 1])
                lower_freq = frequencies_mhz[i - 1] + frac * (frequencies_mhz[i] - frequencies_mhz[i - 1])
                break
        # Search right
        upper_freq = None
        for i in range(min_swr_idx, len(swr_values) - 1):
            if swr_values[i] < swr_threshold and swr_values[i + 1] >= swr_threshold:
                frac = (swr_threshold - swr_values[i]) / (swr_values[i + 1] - swr_values[i])
                upper_freq = frequencies_mhz[i] + frac * (frequencies_mhz[i + 1] - frequencies_mhz[i])
                break
        if lower_freq is not None and upper_freq is not None:
            return (lower_freq, upper_freq)
        return None

    # ------------------------------------------------------------------
    # Plotting
    # ------------------------------------------------------------------

    def plot_impedance(
        self,
        plot_type: Literal["swr_vs_freq", "smith_chart", "z_vs_freq"],
        *,
        format: Literal["svg", "png"] = "svg",
        reference_impedance: float = 50.0,
        width: int = 800,
        height: int = 600,
    ) -> bytes:
        """Generate an impedance-related plot.

        Args:
            plot_type: Type of plot ("swr_vs_freq", "smith_chart", or "z_vs_freq").
            format: Output image format ("svg" or "png", default "svg").
            reference_impedance: Reference impedance for SWR (default 50.0).
            width: Image width in pixels (100-2000, default 800).
            height: Image height in pixels (100-2000, default 600).

        Returns:
            Raw image bytes (SVG or PNG).

        Raises:
            ModelError: If no simulation results or insufficient frequency points.
            ValidationError: If parameters are out of range.
        """
        # 1. Pre-check: simulation results must exist
        if not self._state.has_results():
            raise ModelError("No simulation results available. Call run_simulation first.")

        results = self._state.simulation_results

        # 2. Pre-check: at least 2 frequency points
        if len(results.impedance_data) < 2:
            raise ModelError(
                f"At least 2 frequency points are required for plotting. "
                f"Current results contain {len(results.impedance_data)} point(s)."
            )

        # 3. Validate params via Pydantic model
        try:
            validated = PlotImpedanceInput(
                plot_type=plot_type,
                format=format,
                reference_impedance=reference_impedance,
                width=width,
                height=height,
            )
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        # Use validated values
        plot_type = validated.plot_type
        format = validated.format
        reference_impedance = validated.reference_impedance
        width = validated.width
        height = validated.height

        # 4. Extract and sort data from state
        frequencies_mhz = [pt.frequency_mhz for pt in results.impedance_data]
        resistances = [pt.resistance_ohms for pt in results.impedance_data]
        reactances = [pt.reactance_ohms for pt in results.impedance_data]

        sorted_data = sorted(zip(frequencies_mhz, resistances, reactances), key=lambda t: t[0])
        frequencies_mhz = [t[0] for t in sorted_data]
        resistances = [t[1] for t in sorted_data]
        reactances = [t[2] for t in sorted_data]

        # 5. Get renderer and render
        try:
            renderer = get_renderer(plot_type)

            if plot_type == "swr_vs_freq":
                swr_values = self._compute_swr_values(resistances, reactances, reference_impedance)
                min_swr_idx = swr_values.index(min(swr_values))
                min_swr_freq = frequencies_mhz[min_swr_idx]
                bandwidth_edges = self._find_swr_bandwidth_edges(frequencies_mhz, swr_values, 2.0)
                result = renderer.render_swr_plot(
                    frequencies_mhz=frequencies_mhz,
                    swr_values=swr_values,
                    min_swr_freq=min_swr_freq,
                    bandwidth_edges=bandwidth_edges,
                    format=format,
                    watermark=None,
                    width_px=width,
                    height_px=height,
                )
            elif plot_type == "smith_chart":
                result = renderer.render_smith_chart(
                    frequencies_mhz=frequencies_mhz,
                    resistances=resistances,
                    reactances=reactances,
                    reference_impedance=reference_impedance,
                    format=format,
                    watermark=None,
                    width_px=width,
                    height_px=height,
                )
            else:  # z_vs_freq
                result = renderer.render_impedance_plot(
                    frequencies_mhz=frequencies_mhz,
                    resistances=resistances,
                    reactances=reactances,
                    format=format,
                    watermark=None,
                    width_px=width,
                    height_px=height,
                )
        except (ModelError, ValidationError, SimulationError):
            raise
        except Exception as e:
            raise SimulationError(f"Rendering failed for plot type '{plot_type}': {e}") from e

        return result.image_bytes

    def plot_radiation_pattern(
        self,
        plot_type: Literal["polar", "rectangular", "3d_surface"],
        *,
        frequency_mhz: Optional[float] = None,
        plane: Literal["E", "H", "both"] = "both",
        format: Literal["svg", "png"] = "svg",
        width: int = 800,
        height: int = 600,
    ) -> Union[bytes, str]:
        """Generate a radiation pattern plot.

        Args:
            plot_type: Type of plot ("polar", "rectangular", or "3d_surface").
            frequency_mhz: Frequency to plot (auto-selects if only one available).
            plane: Cut plane for 2D plots ("E", "H", or "both").
            format: Output format for 2D plots ("svg" or "png", default "svg").
            width: Image width in pixels (100-2000, default 800, ignored for 3D).
            height: Image height in pixels (100-2000, default 600, ignored for 3D).

        Returns:
            Raw image bytes for 2D plots, or HTML string for 3D surface.

        Raises:
            ModelError: If no pattern data is available or data is insufficient for 3D.
            ValidationError: If frequency selection is ambiguous or params are invalid.
            SimulationError: If rendering fails.
        """
        # 0. Validate inputs via Pydantic model
        try:
            validated = PlotRadiationPatternInput(
                plot_type=plot_type,
                frequency_mhz=frequency_mhz,
                plane=plane,
                format=format,
                width=width,
                height=height,
            )
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        # Use validated values
        plot_type = validated.plot_type
        frequency_mhz = validated.frequency_mhz
        plane = validated.plane
        format = validated.format
        width = validated.width
        height = validated.height

        # 1. Pre-check: simulation results must exist
        if not self._state.has_results():
            raise ModelError("No simulation results available. Call run_simulation first.")

        results = self._state.simulation_results

        # 2. Frequency auto-selection
        if frequency_mhz is None:
            available = list(results.radiation_patterns.keys())
            if not available:
                raise ModelError(
                    "No radiation pattern data available. "
                    "Call get_radiation_pattern first to generate pattern data."
                )
            if len(available) > 1:
                freq_list = ", ".join(f"{f:.3f}" for f in sorted(available))
                raise ValidationError(
                    f"Multiple frequencies have pattern data. "
                    f"Specify frequency_mhz. Available: {freq_list}"
                )
            frequency_mhz = available[0]

        # 3. Check pattern data exists for the requested frequency
        matched_key = self._find_pattern_frequency(results.radiation_patterns, frequency_mhz)
        if matched_key is None:
            available = list(results.radiation_patterns.keys())
            if not available:
                raise ModelError(
                    "No radiation pattern data available. "
                    "Call get_radiation_pattern first."
                )
            freq_list = ", ".join(f"{f:.3f}" for f in sorted(available))
            raise ModelError(
                f"No radiation pattern data for frequency {frequency_mhz:.3f} MHz. "
                f"Available: {freq_list}"
            )

        pattern_data = results.radiation_patterns[matched_key]

        # 4. Dispatch based on plot_type
        if plot_type in ("polar", "rectangular"):
            # Extract plane data
            try:
                if plane == "E":
                    angles, gains = self._extract_e_plane_cut(pattern_data)
                    plane_label = "E-plane"
                    second_trace = None
                elif plane == "H":
                    angles, gains = self._extract_h_plane_cut(pattern_data)
                    plane_label = "H-plane"
                    second_trace = None
                else:  # "both"
                    angles, gains = self._extract_e_plane_cut(pattern_data)
                    plane_label = "E-plane"
                    h_angles, h_gains = self._extract_h_plane_cut(pattern_data)
                    second_trace = (h_angles, h_gains, "H-plane")
            except ValueError as e:
                raise ModelError(f"Pattern extraction failed: {e}") from e

            try:
                renderer = get_renderer(plot_type)
                if plot_type == "polar":
                    result = renderer.render_polar_pattern(
                        angles_deg=angles,
                        gains_dbi=gains,
                        plane_label=plane_label,
                        second_trace=second_trace,
                        format=format,
                        watermark=None,
                        width_px=width,
                        height_px=height,
                    )
                else:
                    result = renderer.render_rectangular_pattern(
                        angles_deg=angles,
                        gains_dbi=gains,
                        plane_label=plane_label,
                        second_trace=second_trace,
                        format=format,
                        watermark=None,
                        width_px=width,
                        height_px=height,
                    )
            except (ModelError, ValidationError, SimulationError):
                raise
            except Exception as e:
                raise SimulationError(f"Rendering failed for plot type '{plot_type}': {e}") from e

            return result.image_bytes

        else:  # 3d_surface
            # Build sorted unique theta and phi arrays
            theta_set = set()
            phi_set = set()
            for pt in pattern_data.points:
                theta_set.add(pt.elevation_deg)
                phi_set.add(pt.azimuth_deg)

            theta_deg = sorted(theta_set)
            phi_deg = sorted(phi_set)

            # Validate minimum grid dimensions
            if len(theta_deg) < 4 or len(phi_deg) < 4:
                raise ModelError(
                    f"Insufficient pattern data for 3D rendering. "
                    f"At least 4 unique theta × 4 unique phi values required. "
                    f"Found {len(theta_deg)} theta × {len(phi_deg)} phi."
                )

            # Build gain map
            gain_map: dict = {}
            for pt in pattern_data.points:
                gain_map[(pt.elevation_deg, pt.azimuth_deg)] = pt.gain_dbi

            # Validate complete rectangular grid (reject incomplete grids)
            missing_points = 0
            for t in theta_deg:
                for p in phi_deg:
                    if (t, p) not in gain_map:
                        missing_points += 1

            if missing_points > 0:
                raise ModelError(
                    f"Radiation pattern data does not form a complete rectangular grid. "
                    f"Missing {missing_points} of {len(theta_deg) * len(phi_deg)} expected points. "
                    f"A full spherical pattern is required for 3D rendering."
                )

            # Build gain grid
            gain_dbi_grid: list = []
            for t in theta_deg:
                row: list = []
                for p in phi_deg:
                    row.append(gain_map[(t, p)])
                gain_dbi_grid.append(row)

            try:
                renderer = get_renderer("3d_surface")
                result = renderer.render_3d_surface(
                    theta_deg=theta_deg,
                    phi_deg=phi_deg,
                    gain_dbi_grid=gain_dbi_grid,
                    watermark=None,
                )
            except (ModelError, ValidationError, SimulationError):
                raise
            except Exception as e:
                raise SimulationError(f"Rendering failed for plot type '3d_surface': {e}") from e

            return result.html_content

    def plot_geometry(self) -> str:
        """Generate an interactive 3D visualization of the antenna wire geometry.

        Returns:
            Self-contained HTML string with Plotly.js visualization.

        Raises:
            ModelError: If no model exists.
        """
        # Pre-check: model must exist
        if not self._state.has_model():
            raise ModelError("No antenna model exists. Call create_model or load_model first.")

        model_input = self._state.model_input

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

        # Get renderer and render (NO watermark)
        try:
            renderer = get_renderer("geometry")
            result = renderer.render_geometry(
                wires=wires_data,
                feed_points=feed_points,
                ground_type=ground_type,
                watermark=None,
            )
        except (ModelError, ValidationError, SimulationError):
            raise
        except Exception as e:
            raise SimulationError(f"Geometry rendering failed: {e}") from e

        # Return HTML content as string
        return result.html_content

    # ------------------------------------------------------------------
    # Optimization (stub — implemented in a later task)
    # ------------------------------------------------------------------

    def optimize(
        self,
        wire_index: int,
        property: Literal["length", "height", "x1", "y1", "z1", "x2", "y2", "z2"],
        bounds: Tuple[float, float],
        metric: Literal["min_swr", "max_gain", "target_impedance"],
        frequency_mhz: float,
        *,
        tolerance: float = 0.001,
        max_iterations: int = 50,
        threshold: Optional[float] = None,
        target_real: Optional[float] = None,
        target_imag: Optional[float] = None,
    ) -> OptimizationResult:
        """Optimize a single antenna parameter against a target metric.

        Args:
            wire_index: Index of the wire to modify (0-based).
            property: Which geometric property to vary.
            bounds: (min, max) range in meters for the parameter.
            metric: Optimization target ("min_swr", "max_gain", or "target_impedance").
            frequency_mhz: Frequency for evaluation.
            tolerance: Convergence criterion in meters (default 0.001).
            max_iterations: Maximum number of simulation evaluations (default 50).
            threshold: Goal satisfaction threshold (optional).
            target_real: Target resistance for "target_impedance" metric.
            target_imag: Target reactance for "target_impedance" metric.

        Returns:
            OptimizationResult with optimal_value, achieved_metric, iterations, etc.

        Raises:
            ModelError: If no model exists.
            ValidationError: If parameters are invalid (out of range, missing required fields).
            SimulationError: If all optimization iterations fail.
        """
        # 1. Pre-check: model must exist
        if not self._state.has_model():
            raise ModelError("No antenna model exists. Call create_model or load_model first.")

        # 2. Construct and validate input
        try:
            parameter = OptimizeAntennaParameterSpec(
                wire_index=wire_index,
                property=property,
                bounds=bounds,
            )
            target_kwargs: dict = {"metric": metric, "frequency_mhz": frequency_mhz}
            if threshold is not None:
                target_kwargs["threshold"] = threshold
            if target_real is not None:
                target_kwargs["target_real"] = target_real
            if target_imag is not None:
                target_kwargs["target_imag"] = target_imag
            target = OptimizeAntennaTargetSpec(**target_kwargs)
            validated_input = OptimizeAntennaInput(
                parameter=parameter,
                target=target,
                tolerance=tolerance,
                max_iterations=max_iterations,
            )
        except pydantic.ValidationError as e:
            raise ValidationError(str(e)) from e

        # 3. Delegate to model_manager
        response = model_manager.optimize_antenna(validated_input, self._state)

        # 4. Check response
        if not response.get("success"):
            self._raise_for_response(response)

        # 5. Construct result
        data = response["data"]
        return OptimizationResult(
            optimal_value=data["optimal_value"],
            achieved_metric=data["achieved_metric"],
            iterations=data["iterations"],
            converged=data["converged"],
            goal_satisfied=data.get("goal_satisfied"),
            warnings=data.get("warnings", []),
        )
