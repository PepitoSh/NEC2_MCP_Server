"""Result dataclasses returned by Simulator methods."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class ModelInfo:
    """Returned by create_model() and load_model()."""
    wire_count: int          # Number of wires in the model
    source_count: int        # Number of excitation sources
    load_count: int          # Number of loading elements
    ground_type: str         # "free_space", "perfect", or "real"
    total_segments: int      # Sum of all wire segment counts


@dataclass
class ImpedancePoint:
    """A single impedance measurement at one frequency."""
    frequency_mhz: float     # Frequency in MHz
    resistance_ohms: float   # Feed-point resistance (R)
    reactance_ohms: float    # Feed-point reactance (X)
    swr: float               # SWR relative to reference impedance


@dataclass
class SimulationResult:
    """Returned by run_simulation()."""
    frequency_count: int             # Number of frequencies simulated
    frequencies_mhz: List[float]     # List of simulated frequencies
    impedance: List[ImpedancePoint]  # Impedance at each frequency (SWR uses 50Ω ref)


@dataclass
class ImpedanceResult:
    """Returned by get_impedance()."""
    reference_impedance_ohms: float          # Reference Z0 used for SWR
    impedance_points: List[ImpedancePoint]   # Per-frequency R, X, SWR
    min_swr: float                           # Minimum SWR value in the data
    min_swr_frequency_mhz: float            # Frequency where min SWR occurs
    bandwidth_2to1_mhz: Optional[Tuple[float, float]]  # (low, high) edges or None


@dataclass
class PatternPoint:
    """A single radiation pattern data point."""
    azimuth_deg: float       # Phi angle
    elevation_deg: float     # Theta angle
    gain_dbi: float          # Gain in dBi


@dataclass
class PatternResult:
    """Returned by get_radiation_pattern()."""
    frequency_mhz: float                     # Frequency this pattern was computed at
    points: List[PatternPoint]               # All pattern data points
    max_gain_dbi: float                      # Peak gain
    max_gain_azimuth_deg: float              # Azimuth of peak
    max_gain_elevation_deg: float            # Elevation of peak
    front_to_back_ratio_db: Optional[float]  # F/B ratio, None if not computable


@dataclass
class PlaneBeamwidth:
    """Beamwidth result for a single plane (E or H)."""
    beamwidth_deg: float              # Angular width at threshold below peak
    beam_center_deg: float            # Angle of peak gain in this plane
    directivity_dbi: float            # Peak gain in this plane cut
    warnings: List[str] = field(default_factory=list)  # Non-fatal issues


@dataclass
class BeamwidthResult:
    """Returned by get_beamwidth()."""
    frequency_mhz: float                      # Frequency analyzed
    e_plane: Optional[PlaneBeamwidth]         # None if plane="H" requested
    h_plane: Optional[PlaneBeamwidth]         # None if plane="E" requested


@dataclass
class OptimizationResult:
    """Returned by optimize()."""
    optimal_value: float            # The parameter value that optimized the metric
    achieved_metric: float          # The metric value at optimal (SWR, gain dBi, or distance)
    iterations: int                 # Number of simulation evaluations performed
    converged: bool                 # Whether the search interval reached tolerance
    goal_satisfied: Optional[bool]  # None if no threshold provided
    warnings: List[str] = field(default_factory=list)  # Non-fatal issues during optimization
