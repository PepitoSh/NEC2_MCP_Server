"""Native JSON format serializer for antenna models.

Converts between the server's internal model data and the native JSON format
(schema version 1.0). Designed for database storage and RAG processing.
"""

import json
import math
from dataclasses import dataclass
from typing import Optional

from pydantic import ValidationError

from .models import (
    CreateAntennaModelInput,
    ImpedancePoint,
    NativeMetadataInput,
    RadiationPatternData,
    RadiationPatternPoint,
    SimulationResults,
)


@dataclass
class NativeDocument:
    """Validated native JSON document."""

    schema_version: str
    metadata: dict  # {name, description, tags}
    model_input: CreateAntennaModelInput
    simulation: Optional[SimulationResults]


class NativeFormatError(Exception):
    """Raised when native format parsing/validation fails."""

    def __init__(self, message: str, is_json_error: bool = False):
        self.message = message
        self.is_json_error = is_json_error
        super().__init__(message)


def _compute_swr(resistance: float, reactance: float, z0: float = 50.0) -> float:
    """Compute SWR against reference impedance.

    SWR = (1 + |gamma|) / (1 - |gamma|)
    where gamma = (Z - Z0) / (Z + Z0), Z = R + jX

    Returns a finite value capped at 999.99 (matching get_impedance behavior).
    """
    z = complex(resistance, reactance)
    z_ref = complex(z0, 0)
    denominator = z + z_ref
    if abs(denominator) == 0:
        return 999.99
    gamma = abs((z - z_ref) / denominator)
    if gamma >= 1.0:
        return 999.99
    swr = (1.0 + gamma) / (1.0 - gamma)
    return min(swr, 999.99)


def serialize_native(
    model_input: CreateAntennaModelInput,
    metadata: NativeMetadataInput,
    simulation_results: Optional[SimulationResults],
) -> str:
    """Serialize model + simulation results to native JSON string.

    SWR is computed against 50-ohm reference for each impedance point.
    Radiation patterns are keyed by frequency (MHz) as string.
    All numeric values use full double-precision via json module.
    """
    # Build model section
    wires = []
    for wire in model_input.wires:
        wires.append({
            "x1": wire.x1,
            "y1": wire.y1,
            "z1": wire.z1,
            "x2": wire.x2,
            "y2": wire.y2,
            "z2": wire.z2,
            "segments": wire.segments,
            "radius": wire.radius,
        })

    sources = []
    for source in model_input.sources:
        sources.append({
            "wire_index": source.wire_index,
            "segment_index": source.segment_index,
            "voltage_real": source.voltage_real,
            "voltage_imag": source.voltage_imag,
        })

    loads = None
    if model_input.loads is not None:
        loads = []
        for load in model_input.loads:
            loads.append({
                "wire_index": load.wire_index,
                "segment_index": load.segment_index,
                "resistance": load.resistance,
                "inductance": load.inductance,
                "capacitance": load.capacitance,
            })

    ground = None
    if model_input.ground is not None:
        ground = {
            "type": model_input.ground.type,
            "conductivity": model_input.ground.conductivity,
            "dielectric_constant": model_input.ground.dielectric_constant,
        }

    model_section = {
        "wires": wires,
        "sources": sources,
        "loads": loads,
        "ground": ground,
    }

    # Build simulation section
    simulation_section = None
    if simulation_results is not None:
        impedance = []
        for point in simulation_results.impedance_data:
            swr = _compute_swr(point.resistance_ohms, point.reactance_ohms)
            impedance.append({
                "frequency_mhz": point.frequency_mhz,
                "resistance_ohms": point.resistance_ohms,
                "reactance_ohms": point.reactance_ohms,
                "swr": swr,
            })

        radiation_patterns = {}
        for freq_mhz, pattern_data in simulation_results.radiation_patterns.items():
            points = []
            for pt in pattern_data.points:
                points.append({
                    "azimuth_deg": pt.azimuth_deg,
                    "elevation_deg": pt.elevation_deg,
                    "gain_dbi": pt.gain_dbi,
                })

            pattern_entry = {
                "points": points,
                "max_gain_dbi": pattern_data.max_gain_dbi,
                "max_gain_azimuth_deg": pattern_data.max_gain_azimuth_deg,
                "max_gain_elevation_deg": pattern_data.max_gain_elevation_deg,
            }
            if pattern_data.front_to_back_ratio_db is not None:
                pattern_entry["front_to_back_ratio_db"] = (
                    pattern_data.front_to_back_ratio_db
                )

            # Key by frequency as string
            freq_key = str(freq_mhz)
            radiation_patterns[freq_key] = pattern_entry

        simulation_section = {
            "frequencies_mhz": simulation_results.frequencies_mhz,
            "impedance": impedance,
            "radiation_patterns": radiation_patterns,
        }

    # Build complete document
    document = {
        "schema_version": "1.0",
        "metadata": {
            "name": metadata.name,
            "description": metadata.description,
            "tags": list(metadata.tags),
        },
        "model": model_section,
        "simulation": simulation_section,
    }

    return json.dumps(document, allow_nan=False)


def deserialize_native(content: str) -> NativeDocument:
    """Parse and validate native JSON content. Returns structured document.

    Raises NativeFormatError with specific message on:
    - Malformed JSON (parsing error, no further validation attempted)
    - Unsupported schema_version
    - Invalid model data (same rules as create_antenna_model)
    """
    # Step 1: Parse JSON
    try:
        data = json.loads(content)
    except json.JSONDecodeError as e:
        raise NativeFormatError(f"JSON parsing error: {e}", is_json_error=True)

    # Step 1.5: Ensure parsed data is a dict
    if not isinstance(data, dict):
        raise NativeFormatError(
            f"Expected a JSON object, got {type(data).__name__}", is_json_error=False
        )

    # Step 2: Validate schema_version
    version = data.get("schema_version")
    if version != "1.0":
        raise NativeFormatError(f"Unsupported schema version: {version}")

    # Step 3: Extract and validate model section
    model_section = data.get("model")
    if not isinstance(model_section, dict):
        raise NativeFormatError("Model validation error: 'model' must be a JSON object")
    try:
        model_input = CreateAntennaModelInput(**model_section)
    except (ValidationError, TypeError, OverflowError) as e:
        raise NativeFormatError(f"Model validation error: {e}")

    # Step 4: Extract and validate metadata
    metadata = data.get("metadata", {})
    if not isinstance(metadata, dict):
        raise NativeFormatError(
            f"Model validation error: 'metadata' must be a JSON object, got {type(metadata).__name__}"
        )
    try:
        NativeMetadataInput(**metadata)
    except (ValidationError, TypeError) as e:
        raise NativeFormatError(f"Model validation error: invalid metadata: {e}")

    # Step 5: Reconstruct simulation results if present
    simulation = None
    simulation_section = data.get("simulation")
    if simulation_section is not None:
        if not isinstance(simulation_section, dict):
            raise NativeFormatError(
                "Model validation error: 'simulation' must be a JSON object or null"
            )

        # Validate frequencies_mhz
        frequencies_mhz = simulation_section.get("frequencies_mhz", [])
        if not isinstance(frequencies_mhz, list):
            raise NativeFormatError(
                "Model validation error: 'simulation.frequencies_mhz' must be an array"
            )
        for i, f in enumerate(frequencies_mhz):
            if not isinstance(f, (int, float)) or not math.isfinite(f):
                raise NativeFormatError(
                    f"Model validation error: 'simulation.frequencies_mhz[{i}]' must be a finite number"
                )

        # Build ImpedancePoint objects (ignore swr field, it's computed at save)
        impedance_data = []
        raw_impedance = simulation_section.get("impedance", [])
        if not isinstance(raw_impedance, list):
            raise NativeFormatError(
                "Model validation error: 'simulation.impedance' must be an array"
            )
        for i, imp in enumerate(raw_impedance):
            if not isinstance(imp, dict):
                raise NativeFormatError(
                    f"Model validation error: 'simulation.impedance[{i}]' must be a JSON object"
                )
            try:
                freq = imp["frequency_mhz"]
                resistance = imp["resistance_ohms"]
                reactance = imp["reactance_ohms"]
            except KeyError as e:
                raise NativeFormatError(
                    f"Model validation error: 'simulation.impedance[{i}]' missing required field {e}"
                )
            for field_name, value in [("frequency_mhz", freq), ("resistance_ohms", resistance), ("reactance_ohms", reactance)]:
                if not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise NativeFormatError(
                        f"Model validation error: 'simulation.impedance[{i}].{field_name}' must be a finite number"
                    )
            impedance_data.append(
                ImpedancePoint(
                    frequency_mhz=float(freq),
                    resistance_ohms=float(resistance),
                    reactance_ohms=float(reactance),
                )
            )

        # Build RadiationPatternData objects from radiation_patterns dict
        radiation_patterns: dict[float, RadiationPatternData] = {}
        raw_patterns = simulation_section.get("radiation_patterns", {})
        if not isinstance(raw_patterns, dict):
            raise NativeFormatError(
                "Model validation error: 'simulation.radiation_patterns' must be a JSON object"
            )
        for freq_key, pattern_entry in raw_patterns.items():
            try:
                freq_mhz = float(freq_key)
            except (ValueError, TypeError):
                raise NativeFormatError(
                    f"Model validation error: radiation pattern key '{freq_key}' must be a numeric string"
                )
            if not isinstance(pattern_entry, dict):
                raise NativeFormatError(
                    f"Model validation error: 'simulation.radiation_patterns[\"{freq_key}\"]' must be a JSON object"
                )

            # Validate required scalar fields
            for field_name in ["max_gain_dbi", "max_gain_azimuth_deg", "max_gain_elevation_deg"]:
                if field_name not in pattern_entry:
                    raise NativeFormatError(
                        f"Model validation error: 'simulation.radiation_patterns[\"{freq_key}\"]' missing required field '{field_name}'"
                    )
                val = pattern_entry[field_name]
                if not isinstance(val, (int, float)) or not math.isfinite(val):
                    raise NativeFormatError(
                        f"Model validation error: 'simulation.radiation_patterns[\"{freq_key}\"].{field_name}' must be a finite number"
                    )

            # Validate optional front_to_back_ratio_db
            ftb = pattern_entry.get("front_to_back_ratio_db")
            if ftb is not None:
                if not isinstance(ftb, (int, float)) or not math.isfinite(ftb):
                    raise NativeFormatError(
                        f"Model validation error: 'simulation.radiation_patterns[\"{freq_key}\"].front_to_back_ratio_db' must be a finite number or null"
                    )

            # Validate points array
            raw_points = pattern_entry.get("points", [])
            if not isinstance(raw_points, list):
                raise NativeFormatError(
                    f"Model validation error: 'simulation.radiation_patterns[\"{freq_key}\"].points' must be an array"
                )
            points = []
            for j, pt in enumerate(raw_points):
                if not isinstance(pt, dict):
                    raise NativeFormatError(
                        f"Model validation error: 'simulation.radiation_patterns[\"{freq_key}\"].points[{j}]' must be a JSON object"
                    )
                for pt_field in ["azimuth_deg", "elevation_deg", "gain_dbi"]:
                    if pt_field not in pt:
                        raise NativeFormatError(
                            f"Model validation error: 'simulation.radiation_patterns[\"{freq_key}\"].points[{j}]' missing '{pt_field}'"
                        )
                    val = pt[pt_field]
                    if not isinstance(val, (int, float)) or not math.isfinite(val):
                        raise NativeFormatError(
                            f"Model validation error: 'simulation.radiation_patterns[\"{freq_key}\"].points[{j}].{pt_field}' must be a finite number"
                        )
                points.append(
                    RadiationPatternPoint(
                        azimuth_deg=float(pt["azimuth_deg"]),
                        elevation_deg=float(pt["elevation_deg"]),
                        gain_dbi=float(pt["gain_dbi"]),
                    )
                )
            radiation_patterns[freq_mhz] = RadiationPatternData(
                points=points,
                max_gain_dbi=float(pattern_entry["max_gain_dbi"]),
                max_gain_azimuth_deg=float(pattern_entry["max_gain_azimuth_deg"]),
                max_gain_elevation_deg=float(pattern_entry["max_gain_elevation_deg"]),
                front_to_back_ratio_db=float(ftb) if ftb is not None else None,
            )

        simulation = SimulationResults(
            frequencies_mhz=[float(f) for f in frequencies_mhz],
            impedance_data=impedance_data,
            has_radiation_pattern=bool(radiation_patterns),
            radiation_patterns=radiation_patterns,
        )

    return NativeDocument(
        schema_version=version,
        metadata=metadata,
        model_input=model_input,
        simulation=simulation,
    )
