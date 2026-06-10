"""Pydantic validation models and internal domain dataclasses for the NEC2 MCP Server.

This module contains:
- Wire and geometry validation models (WireDefinition, ExcitationSource, LoadingElement, GroundModel)
- Frequency specification models (FrequencySweep, FrequencySpec)
- Radiation pattern and impedance input models (AngularRange, GetRadiationPatternInput, GetImpedanceInput)
- Internal domain dataclasses (ModelMetadata, SimulationResults, ImpedancePoint, RadiationPatternPoint, RadiationPatternData)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field, StrictInt, StrictFloat, field_validator, model_validator


# =============================================================================
# Task 2.1: Wire and geometry validation models
# Requirements: 1.2, 1.4, 1.7, 1.8, 1.11
# =============================================================================


class WireDefinition(BaseModel):
    """A wire segment defined by start/end points, segment count, and radius.

    All coordinates must be finite numbers. The wire must have non-zero length.
    Segments must be between 1 and 2000. Radius must be positive and finite.
    """

    x1: float
    y1: float
    z1: float
    x2: float
    y2: float
    z2: float
    segments: StrictInt
    radius: float

    @field_validator("x1", "y1", "z1", "x2", "y2", "z2")
    @classmethod
    def coordinates_must_be_finite(cls, v: float, info) -> float:
        if not math.isfinite(v):
            raise ValueError(f"{info.field_name} must be a finite number, got {v}")
        # Reject values whose scientific notation would exceed the 12-char
        # NEC2 field width (3-digit exponents like ±1e100 produce 13+ chars).
        if abs(v) >= 1e100:
            raise ValueError(
                f"{info.field_name} magnitude must be less than 1e100 for NEC2 format compatibility, got {v}"
            )
        return v

    @field_validator("segments")
    @classmethod
    def segments_must_be_valid(cls, v: int) -> int:
        if v < 1:
            raise ValueError(f"segments must be at least 1, got {v}")
        if v > 2000:
            raise ValueError(f"segments must not exceed 2000, got {v}")
        return v

    @field_validator("radius")
    @classmethod
    def radius_must_be_positive_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"radius must be a finite number, got {v}")
        if v <= 0:
            raise ValueError(f"radius must be positive, got {v}")
        return v

    @model_validator(mode="after")
    def wire_must_have_nonzero_length(self) -> "WireDefinition":
        try:
            length = math.sqrt(
                (self.x2 - self.x1) ** 2
                + (self.y2 - self.y1) ** 2
                + (self.z2 - self.z1) ** 2
            )
        except OverflowError:
            raise ValueError(
                "Wire coordinate deltas are too large to compute length "
                "(overflow in Euclidean distance calculation)"
            )
        if length == 0.0:
            raise ValueError(
                "Wire must have non-zero length: start and end points are identical"
            )
        return self


class ExcitationSource(BaseModel):
    """A voltage source applied to a specific segment of a wire.

    wire_index is 0-based into the wires list.
    segment_index is 1-based on that wire.
    """

    wire_index: StrictInt
    segment_index: StrictInt
    voltage_real: float = 1.0
    voltage_imag: float = 0.0

    @field_validator("wire_index")
    @classmethod
    def wire_index_must_be_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError(f"wire_index must be >= 0, got {v}")
        return v

    @field_validator("segment_index")
    @classmethod
    def segment_index_must_be_positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError(f"segment_index must be >= 1, got {v}")
        return v

    @field_validator("voltage_real", "voltage_imag")
    @classmethod
    def voltage_must_be_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"Voltage must be a finite number, got {v}")
        return v


class LoadingElement(BaseModel):
    """An impedance (R, L, C) applied to a wire segment.

    Resistance, inductance, and capacitance may be zero or negative.
    """

    wire_index: StrictInt
    segment_index: StrictInt
    resistance: float = 0.0
    inductance: float = 0.0
    capacitance: float = 0.0

    @field_validator("wire_index")
    @classmethod
    def wire_index_must_be_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError(f"wire_index must be >= 0, got {v}")
        return v

    @field_validator("segment_index")
    @classmethod
    def segment_index_must_be_positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError(f"segment_index must be >= 1, got {v}")
        return v

    @field_validator("resistance", "inductance", "capacitance")
    @classmethod
    def load_values_must_be_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"Load parameter must be a finite number, got {v}")
        return v


class GroundModel(BaseModel):
    """Ground plane configuration for the antenna simulation.

    For type "real", conductivity must be positive and dielectric_constant >= 1.0.
    """

    type: Literal["free_space", "perfect", "real"]
    conductivity: Optional[float] = None
    dielectric_constant: Optional[float] = None

    @model_validator(mode="after")
    def validate_real_ground_params(self) -> "GroundModel":
        if self.type == "real":
            if self.conductivity is None:
                raise ValueError(
                    "conductivity is required for real ground model"
                )
            if not math.isfinite(self.conductivity):
                raise ValueError(
                    f"conductivity must be a finite number, got {self.conductivity}"
                )
            if self.conductivity <= 0:
                raise ValueError(
                    f"conductivity must be positive for real ground, got {self.conductivity}"
                )
            if self.dielectric_constant is None:
                raise ValueError(
                    "dielectric_constant is required for real ground model"
                )
            if not math.isfinite(self.dielectric_constant):
                raise ValueError(
                    f"dielectric_constant must be a finite number, got {self.dielectric_constant}"
                )
            if self.dielectric_constant < 1.0:
                raise ValueError(
                    f"dielectric_constant must be >= 1.0 for real ground, got {self.dielectric_constant}"
                )
        return self


# =============================================================================
# Task 2.2: Antenna model input validation
# Requirements: 1.1, 1.3, 1.9, 1.10, 1.12
# =============================================================================


class CreateAntennaModelInput(BaseModel):
    """Complete input for creating an antenna model.

    Requires 1–2000 wires, at least 1 source, optional loads, and optional ground.
    Cross-field validation ensures all source/load references point to valid
    wire indices and segment indices within those wires.
    """

    wires: List[WireDefinition]
    sources: List[ExcitationSource]
    loads: Optional[List[LoadingElement]] = None
    ground: Optional[GroundModel] = None

    @field_validator("wires")
    @classmethod
    def wires_must_be_valid_count(cls, v: List[WireDefinition]) -> List[WireDefinition]:
        if len(v) < 1:
            raise ValueError("At least 1 wire is required, got 0")
        if len(v) > 2000:
            raise ValueError(
                f"Maximum 2000 wires allowed, got {len(v)}"
            )
        return v

    @field_validator("sources")
    @classmethod
    def sources_must_not_be_empty(
        cls, v: List[ExcitationSource]
    ) -> List[ExcitationSource]:
        if len(v) < 1:
            raise ValueError("At least 1 excitation source is required, got 0")
        return v

    @model_validator(mode="after")
    def validate_source_references(self) -> "CreateAntennaModelInput":
        """Validate that all source wire_index and segment_index values are valid."""
        num_wires = len(self.wires)
        for i, source in enumerate(self.sources):
            if source.wire_index >= num_wires:
                raise ValueError(
                    f"sources[{i}].wire_index={source.wire_index} is out of range; "
                    f"model has {num_wires} wire(s) (valid indices: 0–{num_wires - 1})"
                )
            wire = self.wires[source.wire_index]
            if source.segment_index > wire.segments:
                raise ValueError(
                    f"sources[{i}].segment_index={source.segment_index} exceeds "
                    f"wire {source.wire_index}'s segment count of {wire.segments}"
                )
        return self

    @model_validator(mode="after")
    def validate_load_references(self) -> "CreateAntennaModelInput":
        """Validate that all load wire_index and segment_index values are valid."""
        if self.loads is None:
            return self
        num_wires = len(self.wires)
        for i, load in enumerate(self.loads):
            if load.wire_index >= num_wires:
                raise ValueError(
                    f"loads[{i}].wire_index={load.wire_index} is out of range; "
                    f"model has {num_wires} wire(s) (valid indices: 0–{num_wires - 1})"
                )
            wire = self.wires[load.wire_index]
            if load.segment_index > wire.segments:
                raise ValueError(
                    f"loads[{i}].segment_index={load.segment_index} exceeds "
                    f"wire {load.wire_index}'s segment count of {wire.segments}"
                )
        return self


# =============================================================================
# Task 2.3: Frequency specification models
# Requirements: 2.1, 2.2, 2.3, 2.5, 2.6, 2.7, 2.8
# =============================================================================


class FrequencySweep(BaseModel):
    """A linear frequency sweep from start to stop with a given step.

    start_mhz must be <= stop_mhz, step_mhz must be positive,
    and the sweep must not produce more than 1000 frequency points.
    """

    start_mhz: float
    stop_mhz: float
    step_mhz: float

    @field_validator("start_mhz", "stop_mhz")
    @classmethod
    def frequency_must_be_positive(cls, v: float, info) -> float:
        if not math.isfinite(v):
            raise ValueError(f"{info.field_name} must be a finite number, got {v}")
        if v <= 0:
            raise ValueError(f"{info.field_name} must be positive, got {v}")
        return v

    @field_validator("step_mhz")
    @classmethod
    def step_must_be_positive(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"step_mhz must be a finite number, got {v}")
        if v <= 0:
            raise ValueError(f"step_mhz must be positive, got {v}")
        return v

    @model_validator(mode="after")
    def validate_sweep(self) -> "FrequencySweep":
        if self.start_mhz > self.stop_mhz:
            raise ValueError(
                f"start_mhz ({self.start_mhz}) must not exceed stop_mhz ({self.stop_mhz})"
            )
        # Calculate number of points: from start to stop inclusive.
        # Guard against overflow when step is tiny relative to range.
        quotient = (self.stop_mhz - self.start_mhz) / self.step_mhz
        if not math.isfinite(quotient) or quotient > 1e15:
            raise ValueError(
                f"Frequency sweep would produce too many points (step_mhz={self.step_mhz} "
                f"is too small for range {self.start_mhz}–{self.stop_mhz} MHz), maximum is 1000"
            )
        num_points = int(quotient) + 1
        # Check if stop_mhz would be appended as an extra point
        last_step_freq = self.start_mhz + (num_points - 1) * self.step_mhz
        if abs(last_step_freq - self.stop_mhz) > self.step_mhz * 1e-6:
            num_points += 1  # stop_mhz will be appended
        if num_points > 1000:
            raise ValueError(
                f"Frequency sweep would produce {num_points} points, maximum is 1000"
            )
        return self


class FrequencySpec(BaseModel):
    """Frequency specification: exactly one of single_mhz, list_mhz, or sweep.

    All frequency values must be positive. Lists must have 1-1000 entries.
    """

    single_mhz: Optional[StrictFloat] = None
    list_mhz: Optional[List[StrictFloat]] = None
    sweep: Optional[FrequencySweep] = None

    @field_validator("single_mhz")
    @classmethod
    def single_must_be_positive(cls, v: Optional[float]) -> Optional[float]:
        if v is not None:
            if not math.isfinite(v):
                raise ValueError(f"single_mhz must be a finite number, got {v}")
            if v <= 0:
                raise ValueError(f"single_mhz must be positive, got {v}")
        return v

    @field_validator("list_mhz")
    @classmethod
    def list_must_be_valid(cls, v: Optional[List[float]]) -> Optional[List[float]]:
        if v is not None:
            if len(v) == 0:
                raise ValueError("list_mhz must not be empty")
            if len(v) > 1000:
                raise ValueError(
                    f"list_mhz must have at most 1000 entries, got {len(v)}"
                )
            for i, freq in enumerate(v):
                if not math.isfinite(freq):
                    raise ValueError(
                        f"All frequencies must be finite numbers, got {freq} at index {i}"
                    )
                if freq <= 0:
                    raise ValueError(
                        f"All frequencies must be positive, got {freq} at index {i}"
                    )
        return v

    @model_validator(mode="after")
    def exactly_one_spec(self) -> "FrequencySpec":
        provided = sum(
            x is not None
            for x in [self.single_mhz, self.list_mhz, self.sweep]
        )
        if provided == 0:
            raise ValueError(
                "Exactly one of single_mhz, list_mhz, or sweep must be provided"
            )
        if provided > 1:
            raise ValueError(
                "Exactly one of single_mhz, list_mhz, or sweep must be provided, "
                f"but {provided} were given"
            )
        return self


# =============================================================================
# Task 2.4: Radiation pattern and impedance input models
# Requirements: 3.2, 3.9, 4.2, 4.7
# =============================================================================


class AngularRange(BaseModel):
    """An angular range with start, stop, and step in degrees.

    step_deg must be >= 1.0. Bounds depend on usage context
    (azimuth: 0-360, elevation: 0-180).
    """

    start_deg: float
    stop_deg: float
    step_deg: float

    @field_validator("step_deg")
    @classmethod
    def step_must_be_at_least_one(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"step_deg must be a finite number, got {v}")
        if v < 1.0:
            raise ValueError(f"step_deg must be >= 1.0, got {v}")
        return v


class GetRadiationPatternInput(BaseModel):
    """Input for the get_radiation_pattern tool.

    Optional azimuth and elevation ranges with defaults of 0-360 step 5
    and 0-180 step 5 respectively. Optional frequency_mhz for multi-freq results.
    Total data points must not exceed 100,000.
    """

    azimuth: Optional[AngularRange] = None
    elevation: Optional[AngularRange] = None
    frequency_mhz: Optional[float] = None

    @field_validator("frequency_mhz")
    @classmethod
    def frequency_must_be_positive_finite(cls, v: Optional[float]) -> Optional[float]:
        if v is not None:
            if not math.isfinite(v):
                raise ValueError(f"frequency_mhz must be a finite number, got {v}")
            if v <= 0:
                raise ValueError(f"frequency_mhz must be positive, got {v}")
        return v

    @model_validator(mode="after")
    def validate_azimuth_bounds(self) -> "GetRadiationPatternInput":
        if self.azimuth is not None:
            if self.azimuth.start_deg < 0 or self.azimuth.stop_deg > 360:
                raise ValueError(
                    f"Azimuth range must be within 0-360 degrees, "
                    f"got {self.azimuth.start_deg}-{self.azimuth.stop_deg}"
                )
            if self.azimuth.start_deg > self.azimuth.stop_deg:
                raise ValueError(
                    f"Azimuth start_deg ({self.azimuth.start_deg}) must not exceed "
                    f"stop_deg ({self.azimuth.stop_deg})"
                )
        return self

    @model_validator(mode="after")
    def validate_elevation_bounds(self) -> "GetRadiationPatternInput":
        if self.elevation is not None:
            if self.elevation.start_deg < 0 or self.elevation.stop_deg > 180:
                raise ValueError(
                    f"Elevation range must be within 0-180 degrees, "
                    f"got {self.elevation.start_deg}-{self.elevation.stop_deg}"
                )
            if self.elevation.start_deg > self.elevation.stop_deg:
                raise ValueError(
                    f"Elevation start_deg ({self.elevation.start_deg}) must not exceed "
                    f"stop_deg ({self.elevation.stop_deg})"
                )
        return self

    @model_validator(mode="after")
    def validate_total_points(self) -> "GetRadiationPatternInput":
        # Use provided ranges or defaults
        if self.azimuth is not None:
            az_start = self.azimuth.start_deg
            az_stop = self.azimuth.stop_deg
            az_step = self.azimuth.step_deg
        else:
            az_start = 0.0
            az_stop = 360.0
            az_step = 5.0

        if self.elevation is not None:
            el_start = self.elevation.start_deg
            el_stop = self.elevation.stop_deg
            el_step = self.elevation.step_deg
        else:
            el_start = 0.0
            el_stop = 180.0
            el_step = 5.0

        az_count = math.ceil((az_stop - az_start) / az_step) + 1
        el_count = math.ceil((el_stop - el_start) / el_step) + 1
        total_points = az_count * el_count

        if total_points > 100_000:
            raise ValueError(
                f"Total data points ({total_points}) exceeds maximum of 100,000. "
                f"Reduce angular range or increase step size."
            )
        return self


class GetImpedanceInput(BaseModel):
    """Input for the get_impedance tool.

    Optional reference_impedance defaults to 50 ohms. Must be positive if provided.
    """

    reference_impedance: Optional[float] = None

    @field_validator("reference_impedance")
    @classmethod
    def reference_impedance_must_be_positive(cls, v: Optional[float]) -> Optional[float]:
        if v is not None:
            if not math.isfinite(v):
                raise ValueError(
                    f"reference_impedance must be a finite number, got {v}"
                )
            if v <= 0:
                raise ValueError(
                    f"reference_impedance must be positive, got {v}"
                )
        return v


# =============================================================================
# Task 2.1: Native metadata input model for save/load
# Requirements: native format metadata validation
# =============================================================================


class NativeMetadataInput(BaseModel):
    """Metadata for native format save operations.

    name must be 1-200 characters. description must be 1-2000 characters.
    tags must have 1-20 items, each 1-50 characters.
    """

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    tags: List[str]

    @field_validator("tags")
    @classmethod
    def tags_must_be_valid(cls, v: List[str]) -> List[str]:
        if len(v) < 1:
            raise ValueError("At least 1 tag is required, got 0")
        if len(v) > 20:
            raise ValueError(f"Maximum 20 tags allowed, got {len(v)}")
        for i, tag in enumerate(v):
            if len(tag) < 1:
                raise ValueError(f"Tag at index {i} must not be empty")
            if len(tag) > 50:
                raise ValueError(
                    f"Tag at index {i} must be at most 50 characters, got {len(tag)}"
                )
        return v


# =============================================================================
# Task 2.2: Save model input validation
# Requirements: save_model format selection and optional parameters
# =============================================================================


class SaveModelInput(BaseModel):
    """Input validation for save_model tool.

    format selects the output format: "native" (JSON) or "nec" (card deck).
    metadata is used when format="native" to provide name/description/tags.
    comments is used when format="nec" to add CM cards (max 20 items, each max 76 chars).
    """

    format: Literal["native", "nec"]
    metadata: Optional[NativeMetadataInput] = None
    comments: Optional[List[str]] = None

    @field_validator("comments")
    @classmethod
    def comments_must_be_valid(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return v
        if len(v) > 20:
            raise ValueError(f"Maximum 20 comments allowed, got {len(v)}")
        for i, comment in enumerate(v):
            if len(comment) > 76:
                raise ValueError(
                    f"Comment at index {i} must be at most 76 characters, got {len(comment)}"
                )
        return v


# =============================================================================
# Task 2.3: Load model input validation
# Requirements: load_model format selection and content size validation
# =============================================================================


class LoadModelInput(BaseModel):
    """Input validation for load_model tool.

    format selects the input format: "native" (JSON) or "nec" (card deck).
    content is the string to parse. Max size depends on format:
      - native: 5,000,000 characters
      - nec: 1,000,000 characters
    """

    format: Literal["native", "nec"]
    content: str

    @model_validator(mode="after")
    def content_size_must_be_within_limit(self) -> "LoadModelInput":
        max_size = 5_000_000 if self.format == "native" else 1_000_000
        if len(self.content) > max_size:
            raise ValueError("Content exceeds maximum size")
        return self


# =============================================================================
# Task 6.1: Internal domain dataclasses
# Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6
# =============================================================================


@dataclass
class ModelMetadata:
    """Metadata describing the current antenna model."""

    wire_count: int
    source_count: int
    load_count: int
    ground_type: str
    total_segments: int


@dataclass
class ImpedancePoint:
    """A single impedance measurement at a specific frequency."""

    frequency_mhz: float
    resistance_ohms: float
    reactance_ohms: float


@dataclass
class RadiationPatternPoint:
    """A single radiation pattern data point."""

    azimuth_deg: float
    elevation_deg: float
    gain_dbi: float


@dataclass
class RadiationPatternData:
    """Complete radiation pattern data for a single frequency."""

    points: List[RadiationPatternPoint]
    max_gain_dbi: float
    max_gain_azimuth_deg: float
    max_gain_elevation_deg: float
    front_to_back_ratio_db: Optional[float] = None


@dataclass
class SimulationResults:
    """Complete results from a simulation run."""

    frequencies_mhz: List[float]
    impedance_data: List[ImpedancePoint]
    has_radiation_pattern: bool
    radiation_patterns: Dict[float, RadiationPatternData] = field(default_factory=dict)


# =============================================================================
# Task 1.5: Analysis & Visualization input models
# Requirements: 1.3, 1.10, 1.11, 1.12, 2.1, 2.3, 2.4, 3.1, 3.4, 6.2, 6.3,
#               6.4, 6.5, 7.1, 7.2, 7.3, 7.4, 7.7, 7.8
# =============================================================================


class GetBeamwidthInput(BaseModel):
    """Input for the get_beamwidth tool.

    frequency_mhz: optional positive float (auto-selected if omitted when single freq).
    plane: which cut plane(s) to compute — "E", "H", or "both" (default "both").
    threshold_db: gain drop in dB from peak used to define beamwidth edges.
                  Must be > 0.0 and <= 40.0 (default 3.0).
    """

    frequency_mhz: Optional[float] = None
    plane: Literal["E", "H", "both"] = "both"
    threshold_db: float = Field(default=3.0, gt=0, le=40)

    @field_validator("frequency_mhz")
    @classmethod
    def frequency_must_be_positive(cls, v: Optional[float]) -> Optional[float]:
        if v is not None:
            if not math.isfinite(v):
                raise ValueError(f"frequency_mhz must be a finite number, got {v}")
            if v <= 0:
                raise ValueError(f"frequency_mhz must be positive, got {v}")
        return v

    @field_validator("threshold_db")
    @classmethod
    def threshold_must_be_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"threshold_db must be a finite number, got {v}")
        return v


class PlotImpedanceInput(BaseModel):
    """Input for the plot_impedance tool.

    plot_type: one of "swr_vs_freq", "smith_chart", "z_vs_freq".
    format: output image format — "svg" (default) or "png".
    reference_impedance: positive float (default 50.0 ohms) for SWR/Smith normalization.
    width: image width in pixels (100–2000). Default 800.
    height: image height in pixels (100–2000). Default 600.
    """

    plot_type: Literal["swr_vs_freq", "smith_chart", "z_vs_freq"]
    format: Literal["svg", "png"] = "svg"
    reference_impedance: float = Field(default=50.0, gt=0)
    width: int = Field(default=800, ge=100, le=2000)
    height: int = Field(default=600, ge=100, le=2000)

    @field_validator("reference_impedance")
    @classmethod
    def reference_impedance_must_be_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"reference_impedance must be a finite number, got {v}")
        return v


class PlotRadiationPatternInput(BaseModel):
    """Input for the plot_radiation_pattern tool.

    plot_type: one of "polar", "rectangular", "3d_surface".
    frequency_mhz: optional positive float for frequency selection.
    plane: which cut plane(s) — "E", "H", or "both" (default "both", 2D only).
    format: output image format — "svg" (default) or "png" (2D only).
    width: image width in pixels (100–2000). Default 800. Ignored for 3d_surface.
    height: image height in pixels (100–2000). Default 600. Ignored for 3d_surface.
    """

    plot_type: Literal["polar", "rectangular", "3d_surface"]
    frequency_mhz: Optional[float] = None
    plane: Literal["E", "H", "both"] = "both"
    format: Literal["svg", "png"] = "svg"
    width: int = Field(default=800, ge=100, le=2000)
    height: int = Field(default=600, ge=100, le=2000)

    @field_validator("frequency_mhz")
    @classmethod
    def frequency_must_be_positive(cls, v: Optional[float]) -> Optional[float]:
        if v is not None:
            if not math.isfinite(v):
                raise ValueError(f"frequency_mhz must be a finite number, got {v}")
            if v <= 0:
                raise ValueError(f"frequency_mhz must be positive, got {v}")
        return v


class OptimizeAntennaParameterSpec(BaseModel):
    """Parameter specification for the optimize_antenna tool.

    wire_index: zero-based index of the wire to modify (>= 0).
    property: which geometric property to vary.
    bounds: two-element list [min, max] where min < max.
    """

    wire_index: StrictInt = Field(ge=0)
    property: Literal["length", "height", "x1", "y1", "z1", "x2", "y2", "z2"]
    bounds: Tuple[float, float]

    @field_validator("bounds")
    @classmethod
    def bounds_must_be_valid(cls, v: Tuple[float, float]) -> Tuple[float, float]:
        if len(v) != 2:
            raise ValueError(f"bounds must have exactly 2 elements, got {len(v)}")
        lower, upper = v
        if not math.isfinite(lower):
            raise ValueError(f"bounds lower value must be finite, got {lower}")
        if not math.isfinite(upper):
            raise ValueError(f"bounds upper value must be finite, got {upper}")
        if lower >= upper:
            raise ValueError(
                f"bounds[0] must be strictly less than bounds[1], got [{lower}, {upper}]"
            )
        return v


class OptimizeAntennaTargetSpec(BaseModel):
    """Target specification for the optimize_antenna tool.

    metric: one of "min_swr", "max_gain", "target_impedance".
    frequency_mhz: positive float — frequency at which to evaluate metric.
    threshold: optional goal satisfaction threshold (metric-specific validation).
    target_real: required when metric is "target_impedance" (desired resistance in ohms).
    target_imag: required when metric is "target_impedance" (desired reactance in ohms).
    """

    metric: Literal["min_swr", "max_gain", "target_impedance"]
    frequency_mhz: float = Field(gt=0)
    threshold: Optional[float] = None
    target_real: Optional[float] = None
    target_imag: Optional[float] = None

    @field_validator("frequency_mhz")
    @classmethod
    def frequency_must_be_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"frequency_mhz must be a finite number, got {v}")
        return v

    @model_validator(mode="after")
    def validate_threshold_and_targets(self) -> "OptimizeAntennaTargetSpec":
        # Metric-specific threshold validation
        if self.threshold is not None:
            if not math.isfinite(self.threshold):
                raise ValueError("threshold must be a finite number")
            if self.metric == "min_swr" and self.threshold <= 1.0:
                raise ValueError(
                    "SWR threshold must be > 1.0, got {0}".format(self.threshold)
                )
            if self.metric == "max_gain" and not math.isfinite(self.threshold):
                raise ValueError("Gain threshold must be a finite value")
            if self.metric == "target_impedance" and self.threshold < 0.0:
                raise ValueError(
                    "Impedance distance threshold must be >= 0.0, got {0}".format(
                        self.threshold
                    )
                )
        # Conditional required fields for target_impedance
        if self.metric == "target_impedance":
            if self.target_real is None:
                raise ValueError(
                    "target_real is required when metric is 'target_impedance'"
                )
            if self.target_imag is None:
                raise ValueError(
                    "target_imag is required when metric is 'target_impedance'"
                )
        # Validate target_real and target_imag are finite if provided
        if self.target_real is not None and not math.isfinite(self.target_real):
            raise ValueError(f"target_real must be a finite number, got {self.target_real}")
        if self.target_imag is not None and not math.isfinite(self.target_imag):
            raise ValueError(f"target_imag must be a finite number, got {self.target_imag}")
        return self


class OptimizeAntennaInput(BaseModel):
    """Input for the optimize_antenna tool.

    parameter: which wire property to vary and its bounds.
    target: optimization goal (metric, frequency, optional threshold).
    tolerance: convergence criterion — stops when interval < tolerance (default 0.001).
    max_iterations: maximum number of simulation evaluations (1-500, default 50).
    """

    parameter: OptimizeAntennaParameterSpec
    target: OptimizeAntennaTargetSpec
    tolerance: float = Field(default=0.001, gt=0)
    max_iterations: StrictInt = Field(default=50, ge=1, le=500)

    @field_validator("tolerance")
    @classmethod
    def tolerance_must_be_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError(f"tolerance must be a finite number, got {v}")
        return v
