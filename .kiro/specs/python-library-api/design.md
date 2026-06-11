# Design Document: Python Library API

## Overview

This design defines a Pythonic library wrapper (`api.py`) around the NEC2 MCP Server's internal `model_manager` module. The library exposes a `Simulator` class that provides:

- **Per-instance state isolation** — each `Simulator` owns its own `ServerState`, enabling multiple concurrent instances
- **Typed parameters and return values** — explicit function signatures with dataclass results
- **Exception-based error handling** — a clear hierarchy (`NEC2Error` → `ValidationError` / `ModelError` / `SimulationError`)
- **Raw bytes for plots** — plot methods call renderers directly and return `PlotResult2D.image_bytes`
- **HTML strings for 3D** — geometry and 3D surface methods return `PlotResult3D.html_content`
- **No watermarks** — watermarking is an MCP server concern; the library does not apply watermarks

The library is purely additive — new modules (`api.py`, `results.py`, `exceptions.py`, `py.typed`) plus a minor `__init__.py` update. No existing files are modified.

## Architecture

```mermaid
graph TD
    subgraph "New Library Layer"
        API[api.py<br/>Simulator class]
        RES[results.py<br/>Result dataclasses]
        EXC[exceptions.py<br/>Exception hierarchy]
    end

    subgraph "Existing Internal Layer (unchanged)"
        MM[model_manager.py<br/>Core NEC2 logic]
        ST[state.py<br/>ServerState]
        MD[models.py<br/>Pydantic validation]
        RND[renderers/<br/>get_renderer factory]
        BW[beamwidth.py<br/>compute_beamwidth]
    end

    API -->|creates & owns| ST
    API -->|calls directly| MM
    API -->|validates via| MD
    API -->|calls directly for plots| RND
    API -->|calls directly for beamwidth| BW
    API -->|returns| RES
    API -->|raises| EXC
```

### Key Architectural Decisions

1. **Direct delegation to `model_manager`** for create/run/get_impedance/get_radiation_pattern/save/load/optimize — these functions already accept `ServerState` as a parameter.

2. **Direct use of renderers and beamwidth** for plotting and beamwidth — `api.py` replicates the ~30 lines of orchestration from `tools.py` (extract data from state, call renderer, return result) rather than calling `tools.py`. This avoids the module-level singleton `_state` and `_watermark_config` dependency. Since renderers already return raw `PlotResult2D.image_bytes`, no base64 encoding/decoding is needed.

3. **No singleton dependency** — The `Simulator` never touches `tools._state` or `tools._watermark_config`. Each instance creates its own `ServerState()` in `__init__`.

4. **Pre-validation before delegation** — The `Simulator` validates inputs via Pydantic models and checks preconditions (`has_model()`, `has_results()`) BEFORE calling `model_manager`. This means most error paths are caught early with deterministic exception types, rather than relying on string-matching `model_manager` error messages.

5. **No watermarks in library API** — Watermarks are a branding/provenance feature for the MCP server. Library users calling programmatically don't need them. All renderer calls pass `watermark=None`.

## Components and Interfaces

### exceptions.py

```python
"""Exception hierarchy for the NEC2 library API."""


class NEC2Error(Exception):
    """Base exception for all NEC2 library errors."""
    pass


class ValidationError(NEC2Error):
    """Raised when input parameters fail validation.

    Wraps Pydantic ValidationError messages into a single string.
    """
    pass


class ModelError(NEC2Error):
    """Raised when a required precondition is not met.

    Examples: no model exists, no simulation results, no pattern data,
    insufficient frequency points for plotting.
    """
    pass


class SimulationError(NEC2Error):
    """Raised when the NEC2 solver encounters an internal error."""
    pass
```

### results.py — Complete Field Tables

```python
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
```

### api.py — Simulator Class (Full Signatures)

```python
"""Python library API for NEC2 antenna simulation."""
from __future__ import annotations

from typing import List, Literal, Optional, Tuple, Union

from .exceptions import ModelError, SimulationError, ValidationError
from .results import (
    BeamwidthResult, ImpedancePoint, ImpedanceResult, ModelInfo,
    OptimizationResult, PatternPoint, PatternResult, PlaneBeamwidth,
    SimulationResult,
)
from .state import ServerState


class Simulator:
    """High-level Python API for NEC2 antenna simulation.

    Each instance owns its own ServerState — multiple Simulators
    can coexist without interfering with each other or with the
    MCP server's module-level state.

    Not thread-safe: callers must protect concurrent access externally.
    """

    def __init__(self) -> None:
        self._state = ServerState()

    def create_model(
        self,
        wires: List[dict],
        sources: List[dict],
        loads: Optional[List[dict]] = None,
        ground: Optional[dict] = None,
    ) -> ModelInfo: ...

    def run_simulation(
        self,
        *,
        frequency_mhz: Optional[float] = None,
        frequencies_mhz: Optional[List[float]] = None,
        sweep: Optional[dict] = None,
    ) -> SimulationResult: ...

    def get_impedance(
        self,
        reference_impedance: float = 50.0,
    ) -> ImpedanceResult: ...

    def get_radiation_pattern(
        self,
        *,
        azimuth: Optional[dict] = None,
        elevation: Optional[dict] = None,
        frequency_mhz: Optional[float] = None,
    ) -> PatternResult: ...

    def get_beamwidth(
        self,
        *,
        frequency_mhz: Optional[float] = None,
        plane: Literal["E", "H", "both"] = "both",
        threshold_db: float = 3.0,
    ) -> BeamwidthResult: ...

    def save_model(
        self,
        format: Literal["native", "nec"],
        *,
        metadata: Optional[dict] = None,
        comments: Optional[List[str]] = None,
    ) -> str: ...

    def load_model(
        self,
        format: Literal["native", "nec"],
        content: str,
    ) -> ModelInfo: ...

    def plot_impedance(
        self,
        plot_type: Literal["swr_vs_freq", "smith_chart", "z_vs_freq"],
        *,
        format: Literal["svg", "png"] = "svg",
        reference_impedance: float = 50.0,
        width: int = 800,
        height: int = 600,
    ) -> bytes: ...

    def plot_radiation_pattern(
        self,
        plot_type: Literal["polar", "rectangular", "3d_surface"],
        *,
        frequency_mhz: Optional[float] = None,
        plane: Literal["E", "H", "both"] = "both",
        format: Literal["svg", "png"] = "svg",
        width: int = 800,
        height: int = 600,
    ) -> Union[bytes, str]: ...

    def plot_geometry(self) -> str: ...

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
    ) -> OptimizationResult: ...
```

## Implementation Strategy

### Method Implementation Pattern

Each method follows this pattern:

1. **Pre-validate inputs** — Construct the appropriate Pydantic model from user arguments. Catch `pydantic.ValidationError` and re-raise as library `ValidationError`.
2. **Check preconditions locally** — Call `self._state.has_model()` / `self._state.has_results()`. Raise `ModelError` immediately if unmet. This avoids relying on model_manager error message strings.
3. **Delegate to internal function** — Call `model_manager.X(validated_input, self._state)`.
4. **Unwrap response** — Check `result["success"]`. If `False`, classify and raise (see table below).
5. **Construct result dataclass** — Map response dict fields to typed dataclass.

### Frequency Parameter Adapter

The public API uses friendlier names than the internal `FrequencySpec`:

```python
# In run_simulation():
spec_kwargs = {}
if frequency_mhz is not None:
    spec_kwargs["single_mhz"] = frequency_mhz
if frequencies_mhz is not None:
    spec_kwargs["list_mhz"] = frequencies_mhz
if sweep is not None:
    spec_kwargs["sweep"] = sweep
# FrequencySpec(**spec_kwargs) validates mutual exclusion
```

### Plotting Implementation (Bypasses tools.py)

For `plot_impedance`, the Simulator replicates the orchestration logic from `tools.py`:

```python
# 1. Check state.has_results() → ModelError
# 2. Check len(impedance_data) >= 2 → ModelError
# 3. Extract frequencies, resistances, reactances from state
# 4. Sort by frequency
# 5. Compute SWR values (reuse tools._compute_swr_values or inline)
# 6. Get renderer via get_renderer(plot_type)
# 7. Call renderer.render_swr_plot(..., watermark=None, width_px=width, height_px=height)
# 8. Return result.image_bytes
```

For `plot_radiation_pattern` and `get_beamwidth`, similar approach using `_extract_e_plane_cut`/`_extract_h_plane_cut` logic and `compute_beamwidth()` from `beamwidth.py`.

**Decision: inline vs. import helpers from tools.py**

The helper functions `_compute_swr_values`, `_find_swr_bandwidth_edges`, `_extract_e_plane_cut`, `_extract_h_plane_cut` are private in `tools.py` (prefixed with `_`). Options:

- **Option A (chosen):** Duplicate these small functions (20-40 lines each) in `api.py` as private helpers. This maintains the "no modifications to existing files" constraint.
- **Option B (deferred):** Extract them to a shared `_helpers.py` module. This would modify `tools.py` imports, violating Requirement 15. Can be done later as a refactor.

### Error Classification Table (Exhaustive)

The Simulator pre-validates most conditions before calling `model_manager`, so few error messages need string-matching. For cases where `model_manager` returns an error:

| Source | Error Pattern | Exception |
|--------|--------------|-----------|
| Pre-check | `not self._state.has_model()` | `ModelError("No antenna model exists...")` |
| Pre-check | `not self._state.has_results()` | `ModelError("No simulation results...")` |
| Pre-check | `len(impedance_data) < 2` | `ModelError("At least 2 frequency points...")` |
| Pre-check | no pattern data for frequency | `ModelError("No radiation pattern data...")` |
| Pydantic | `pydantic.ValidationError` during input construction | `ValidationError(str(e))` |
| model_manager | `"Metadata required"` or `"metadata is required"` | `ValidationError(msg)` |
| model_manager | `"wire_index ... is out of range"` | `ValidationError(msg)` |
| model_manager | `"Unknown metric"` | `ValidationError(msg)` |
| model_manager | `"target_real is required"` / `"target_imag is required"` | `ValidationError(msg)` |
| model_manager | `"Content exceeds maximum size"` | `ValidationError(msg)` |
| model_manager | `"Invalid NEC format"` or parse errors | `ValidationError(msg)` |
| model_manager | `"NEC2 solver error:"` prefix | `SimulationError(msg)` |
| model_manager | `"all simulation evaluations failed"` | `SimulationError(msg)` |
| model_manager | `"failed to restore model"` | `SimulationError(msg)` |
| model_manager | Any other `success=False` message | `SimulationError(msg)` |
| Python exception | Unexpected exception from model_manager | `SimulationError(str(e))` |

**Key principle:** Pre-checks in the Simulator handle all precondition-type errors deterministically. String matching is only needed for errors that slip through to model_manager (validation issues in complex nested objects, solver errors, optimizer failures).

### __init__.py Update

```python
"""NEC2 MCP Server - An MCP server wrapping NEC2 for antenna simulation."""

from .api import Simulator
from .exceptions import ModelError, NEC2Error, SimulationError, ValidationError

__all__ = ["Simulator", "NEC2Error", "ValidationError", "ModelError", "SimulationError"]
```

Additionally, a `py.typed` marker file is created at `src/nec2_mcp_server/py.typed` (empty file) to indicate PEP 561 compliance.

## Data Models

### Input Flow

```mermaid
flowchart LR
    User["User kwargs"] -->|"Simulator adapts names"| Pydantic["Pydantic Model"]
    Pydantic -->|"passes validated input"| MM["model_manager"]
    MM -->|"returns dict envelope"| Unwrap["Simulator unwraps"]
    Unwrap -->|"constructs"| Result["Result dataclass"]
```

### Plotting Flow (Bypasses tools.py)

```mermaid
flowchart LR
    User["plot_impedance(...)"] -->|"validates params"| Check["Pre-check state"]
    Check -->|"extracts data from"| State["self._state"]
    State -->|"computes SWR/extracts planes"| Helpers["Private helpers"]
    Helpers -->|"calls"| Renderer["get_renderer().render_X(watermark=None)"]
    Renderer -->|"returns PlotResult2D"| Bytes["result.image_bytes → user"]
```

### Save/Load Metadata Behavior

| Scenario | metadata param | State has native_metadata | Behavior |
|----------|---------------|--------------------------|----------|
| First native save | Provided | No | Uses provided metadata, stores in state |
| First native save | Omitted | No | Raises `ValidationError` |
| Repeat native save | Omitted | Yes (from prior save/load) | Uses stored metadata |
| Repeat native save | Provided | Yes | Uses provided (overrides stored) |
| NEC save | — | — | metadata ignored, uses comments |
| Native load | — | — | Restores metadata to state |
| NEC load | — | — | Clears metadata from state |

## Correctness Properties

### Property 1: State Isolation

*For any* two Simulator instances and any sequence of operations performed on one instance, the other instance's internal state SHALL remain completely unaffected (no shared mutable state).

**Validates: Requirements 1.2, 1.4**

### Property 2: Valid Model Creation Returns Correct Metadata

*For any* valid wire/source configuration passed to `create_model`, the returned `ModelInfo` SHALL have `wire_count` equal to the number of wires provided, `source_count` equal to the number of sources, and `total_segments` equal to the sum of all wire segment counts.

**Validates: Requirement 2.2**

### Property 3: Invalid Input Raises ValidationError

*For any* invalid input (zero-length wires, out-of-range indices, invalid frequencies, non-positive reference impedance, malformed content), the Simulator SHALL raise a `ValidationError` that is a subclass of `NEC2Error`.

**Validates: Requirements 2.3, 3.5, 4.4, 5.4, 13.5**

### Property 4: Model Replacement Discards Results

*For any* Simulator that has completed a simulation, calling `create_model` with a new valid configuration SHALL discard previous simulation results such that `get_impedance()` raises `ModelError`.

**Validates: Requirement 2.4**

### Property 5: Precondition Enforcement

*For any* Simulator without a model, calling `run_simulation`, `get_impedance`, `get_radiation_pattern`, `get_beamwidth`, `save_model`, `plot_impedance`, `plot_radiation_pattern`, `plot_geometry`, or `optimize` SHALL raise a `ModelError`.

**Validates: Requirements 3.4, 4.3, 5.3, 6.3, 7.4, 9.3, 10.4, 11.3, 12.3**

### Property 6: Simulation Returns Correct Frequency Count

*For any* valid frequency specification and a valid model, `run_simulation` SHALL return a `SimulationResult` whose `frequency_count` equals `len(frequencies_mhz)` equals `len(impedance)`.

**Validates: Requirement 3.3**

### Property 7: Native Format Round-Trip

*For any* valid antenna model, saving in native format and then loading the resulting string SHALL produce a `ModelInfo` with identical `wire_count`, `source_count`, `load_count`, `ground_type`, and `total_segments`.

**Validates: Requirement 8.8**

### Property 8: Plot Methods Return Raw Bytes (Not Base64)

*For any* valid simulation state with sufficient data, `plot_impedance` and `plot_radiation_pattern` (polar/rectangular) SHALL return `bytes` where SVG content starts with `<` and PNG content starts with the PNG magic bytes `\x89PNG`.

**Validates: Requirements 9.2, 10.2**

### Property 9: 3D Methods Return HTML Strings

*For any* valid model/pattern data, `plot_geometry` and `plot_radiation_pattern` (3d_surface) SHALL return `str` containing `"plotly"`.

**Validates: Requirements 10.3, 11.2**

### Property 10: Frequency Spec Mutual Exclusion

*For any* call to `run_simulation` providing zero or more than one of `frequency_mhz`, `frequencies_mhz`, `sweep`, the Simulator SHALL raise a `ValidationError`.

**Validates: Requirement 3.1, 3.5**

## Error Handling

### Error Propagation Strategy

The library intercepts errors at two levels:

1. **Pre-validation (Simulator layer)** — Most preconditions and input errors are caught before calling `model_manager`. This provides deterministic exception types without string matching:
   - `self._state.has_model()` → `ModelError`
   - `self._state.has_results()` → `ModelError`
   - `pydantic.ValidationError` during input construction → library `ValidationError`
   - Explicit checks (reference_impedance > 0, content size, etc.) → `ValidationError`

2. **Response classification (post-delegation)** — When `model_manager` returns `{"success": False}`, the error message is classified per the exhaustive table in the Implementation Strategy section. Pre-validation means few errors reach this level.

### Exception Message Quality

All exceptions preserve the original error context:
- `ValidationError` includes which field(s) failed and why (from Pydantic messages)
- `ModelError` includes which precondition is missing (e.g., "No simulation results available. Call run_simulation first.")
- `SimulationError` includes the solver error detail

### No Error Dicts

The library never returns error dictionaries. Every failure path either raises a typed exception or (for bugs) propagates a raw Python exception — which is explicitly NOT a documented failure mode and indicates an implementation defect.

### Thread Safety

A single `Simulator` instance is NOT thread-safe. PyNEC uses C-extension native objects that cannot be safely accessed from multiple threads. Callers requiring concurrent access must protect the instance with an external lock or use separate instances per thread.

## Testing Strategy

### Property-Based Testing (Hypothesis)

Already used in this project (`.hypothesis/` directory exists).

- Minimum 100 examples per property
- Tag: `# Feature: python-library-api, Property N: <description>`
- File: `tests/test_api_properties.py`

### Unit Tests

- File: `tests/test_api.py`
- Covers: smoke tests, specific examples, plotting output types, optimization (expensive — 1-2 examples only), MCP server unchanged verification

### Test Matrix

| Property | Strategy | Notes |
|---|---|---|
| P1: State isolation | PBT | Create two instances, operate on one, verify other unchanged |
| P2: Model metadata | PBT | Generate valid wire configs, verify counts |
| P3: Invalid input → ValidationError | PBT | Generate invalid configs, verify exception type |
| P4: Model replacement | PBT | Create model, simulate, replace, verify error |
| P5: Precondition enforcement | PBT | Fresh instance, call each method, verify ModelError |
| P6: Simulation result structure | PBT | Valid models + frequencies, verify lengths match |
| P7: Native round-trip | PBT | Create model, save native, load, compare ModelInfo |
| P8: Plot returns raw bytes | Unit | 3-5 examples (expensive render) |
| P9: 3D returns HTML | Unit | 2-3 examples (expensive render) |
| P10: Frequency mutual exclusion | PBT | Generate invalid combos, verify ValidationError |
| Optimization | Integration | 1-2 known-good dipole examples |
| MCP unchanged | Integration | Run existing test suite |