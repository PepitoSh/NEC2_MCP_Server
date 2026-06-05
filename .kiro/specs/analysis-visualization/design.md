# Design Document: Analysis & Visualization (Phase 2)

## Overview

This document describes the technical design for the analysis and visualization layer of the NEC2 MCP server. It adds five new tools — `get_beamwidth`, `plot_impedance`, `plot_radiation_pattern`, `plot_geometry`, and `optimize_antenna` — plus a `PlotRenderer` abstraction that strictly decouples tool logic from rendering backends, and an optional server-level watermark configuration.

The design preserves the existing single-model, stateful architecture. All new tools follow the same validation → execution → response envelope pattern established in Phase 1. Rendering is mediated entirely through a Python Protocol (`PlotRenderer`) — the tool layer never imports matplotlib or Plotly directly. This allows backend replacement without touching tool or model_manager code.

### Key Design Decisions

1. **PlotRenderer as strict boundary** — A Python `Protocol` (runtime-checkable) defines the interface for all six plot types. Concrete renderers (`MatplotlibRenderer`, `PlotlyRenderer`) implement this protocol. Tools obtain renderers via a factory — never by direct instantiation.
2. **Stateless renderers** — Each render method call produces output from input data alone. No shared mutable state between calls.
3. **SVG default for 2D, HTML for 3D** — 2D plots default to SVG (resolution-independent, editable, compact for line art). 3D surfaces always return self-contained HTML with embedded Plotly.js (no CDN dependency).
4. **No scipy for optimizer** — Golden section search is implemented directly. The search interval contracts until tolerance is met or max_iterations is reached.
5. **Watermark is server-level config** — Configured once at startup (or via a config parameter), flows as an optional argument through the PlotRenderer interface. Not per-call.
6. **Explicit axis scales** — SWR/impedance plots use linear axes. Polar/rectangular patterns use linear-in-dB. 3D uses linear power gain (10^(dBi/10)) normalized to peak (max radius = 1.0, min radius = 0.01 for nulls).
7. **Penalty values for failed optimizer simulations** — 999.0 (SWR), -999.0 (gain), 999999.0 (impedance distance). This lets the search continue past solver failures.
8. **Optimizer leaves model in optimal state** — After convergence (or max_iterations), the model is set to the best parameter value found.
9. **Polar plots enforce 40 dB dynamic range** — If the data range is less than 40 dB, the radial axis is padded to show at least 40 dB below peak.

## Architecture

```mermaid
graph TD
    Client[MCP Client] -->|stdio JSON-RPC| Server[FastMCP Server]
    Server --> Tools[Tool Handlers - tools.py]
    Tools --> Validation[Pydantic Validation Layer]
    Tools --> RF[Renderer Factory]
    RF --> MR[MatplotlibRenderer]
    RF --> PR[PlotlyRenderer]
    Validation --> MM[Model Manager]
    MM --> PyNEC[PyNEC / nec2++ Engine]
    MM --> State[Server State]
    MM --> BW[Beamwidth Calculator]
    MM --> OPT[Optimizer Engine]
    State -->|holds| AM[Antenna Model]
    State -->|holds| SR[Simulation Results]

    subgraph Rendering Layer
        RF
        MR
        PR
    end
```

### Layer Responsibilities

| Layer | Responsibility |
|-------|---------------|
| **Tool Handlers** | Validate input, check preconditions, delegate to model_manager or renderers via factory |
| **Renderer Factory** | Maps plot type → renderer instance. Single point of renderer configuration. |
| **PlotRenderer Protocol** | Defines the contract for all 6 plot methods. Tools depend only on this. |
| **MatplotlibRenderer** | Implements 2D plots (SWR, Smith, Z, polar, rectangular) producing SVG/PNG bytes |
| **PlotlyRenderer** | Implements 3D surface plot producing self-contained HTML |
| **Model Manager** | Orchestrates simulation, beamwidth computation, optimization |
| **Beamwidth Calculator** | Pure function: pattern data → beamwidth results (interpolation at threshold crossings) |
| **Optimizer Engine** | Golden section search: iterates simulate-evaluate-narrow loop |

### New Module Layout

```
src/nec2_mcp_server/
├── server.py              (modified — register 4 new tools, watermark config)
├── tools.py               (modified — 4 new handlers)
├── model_manager.py       (modified — beamwidth, optimize logic)
├── models.py              (modified — new Pydantic input models)
├── state.py               (unchanged)
├── response.py            (unchanged)
├── renderers/
│   ├── __init__.py        (exports PlotRenderer, get_renderer factory)
│   ├── protocol.py        (PlotRenderer Protocol definition)
│   ├── matplotlib_renderer.py  (2D SVG/PNG implementation)
│   ├── plotly_renderer.py      (3D HTML implementation)
│   └── watermark.py       (WatermarkConfig dataclass)
├── beamwidth.py           (pure beamwidth computation)
└── optimizer.py           (golden section search, no scipy)
```

## Components and Interfaces

### 1. PlotRenderer Protocol (`renderers/protocol.py`)

```python
from typing import Protocol, Optional, runtime_checkable
from dataclasses import dataclass

@dataclass
class PlotResult2D:
    """Result of a 2D rendering operation."""
    image_bytes: bytes        # SVG or PNG content
    mime_type: str            # "image/svg+xml" or "image/png"
    width_px: int             # 200-4096
    height_px: int            # 200-4096

@dataclass
class PlotResult3D:
    """Result of a 3D rendering operation."""
    html_content: str         # Self-contained HTML with embedded Plotly.js
    content_type: str         # "text/html"

@runtime_checkable
class PlotRenderer(Protocol):
    """Abstract interface for all plot generation.
    
    The tool layer depends ONLY on this protocol.
    Never import matplotlib or plotly in tools.py or model_manager.py.
    """

    def render_swr_plot(
        self,
        frequencies_mhz: list[float],
        swr_values: list[float],
        min_swr_freq: float,
        bandwidth_edges: Optional[tuple[float, float]],
        format: str,  # "svg" or "png"
        watermark: Optional["WatermarkConfig"] = None,
    ) -> PlotResult2D: ...

    def render_smith_chart(
        self,
        frequencies_mhz: list[float],
        resistances: list[float],
        reactances: list[float],
        reference_impedance: float,
        format: str,
        watermark: Optional["WatermarkConfig"] = None,
    ) -> PlotResult2D: ...

    def render_impedance_plot(
        self,
        frequencies_mhz: list[float],
        resistances: list[float],
        reactances: list[float],
        format: str,
        watermark: Optional["WatermarkConfig"] = None,
    ) -> PlotResult2D: ...

    def render_polar_pattern(
        self,
        angles_deg: list[float],
        gains_dbi: list[float],
        plane_label: str,
        second_trace: Optional[tuple[list[float], list[float], str]],
        format: str,
        watermark: Optional["WatermarkConfig"] = None,
    ) -> PlotResult2D: ...

    def render_rectangular_pattern(
        self,
        angles_deg: list[float],
        gains_dbi: list[float],
        plane_label: str,
        second_trace: Optional[tuple[list[float], list[float], str]],
        format: str,
        watermark: Optional["WatermarkConfig"] = None,
    ) -> PlotResult2D: ...

    def render_3d_surface(
        self,
        theta_deg: list[float],
        phi_deg: list[float],
        gain_dbi_grid: list[list[float]],  # [theta_idx][phi_idx]
        watermark: Optional["WatermarkConfig"] = None,
    ) -> PlotResult3D: ...

    def render_geometry(
        self,
        wires: list[dict],       # [{x1, y1, z1, x2, y2, z2, radius}]
        sources: list[dict],     # [{wire_index, segment_index}]
        ground_type: Optional[str],  # "free_space", "perfect", "real", or None
        watermark: Optional["WatermarkConfig"] = None,
    ) -> PlotResult3D: ...
```

### 2. Watermark Configuration (`renderers/watermark.py`)

```python
from dataclasses import dataclass
from typing import Optional, Literal

@dataclass
class WatermarkConfig:
    """Server-level watermark configuration.
    
    Exactly one of text or image_base64 must be set.
    """
    text: Optional[str] = None
    image_base64: Optional[str] = None  # base64-encoded PNG or SVG
    opacity: float = 0.15               # 0.05 - 0.5
    position: Literal[
        "bottom_right", "bottom_left",
        "top_right", "top_left", "center"
    ] = "bottom_right"
    font_size_px: int = 10              # for text watermarks (2D)
```

### 3. Renderer Factory (`renderers/__init__.py`)

```python
from typing import Optional
from .protocol import PlotRenderer
from .watermark import WatermarkConfig

# Registry: plot_type -> (module_path, class_name) for lazy loading
_RENDERER_PATHS: dict[str, tuple[str, str]] = {}
_instances: dict[str, PlotRenderer] = {}

def register_renderer(plot_type: str, module_path: str, class_name: str) -> None:
    """Register a renderer class for a plot type using lazy module references."""
    _RENDERER_PATHS[plot_type] = (module_path, class_name)

def get_renderer(plot_type: str) -> PlotRenderer:
    """Obtain a renderer instance for the given plot type.
    
    Raises ValueError if no renderer is registered for the plot type.
    Renderer instances are cached (stateless, so sharing is safe).
    The renderer module is imported on first access, not at package import.
    """
    if plot_type not in _RENDERER_PATHS:
        raise ValueError(f"No renderer registered for plot type: {plot_type}")
    if plot_type not in _instances:
        import importlib
        module_path, class_name = _RENDERER_PATHS[plot_type]
        module = importlib.import_module(module_path)
        renderer_class = getattr(module, class_name)
        _instances[plot_type] = renderer_class()
    return _instances[plot_type]

# Default registration (no heavy imports happen here)
def _register_defaults():
    _mpl = "nec2_mcp_server.renderers.matplotlib_renderer"
    _plotly = "nec2_mcp_server.renderers.plotly_renderer"
    
    for pt in ("swr_vs_freq", "smith_chart", "z_vs_freq", "polar", "rectangular"):
        register_renderer(pt, _mpl, "_MatplotlibRenderer")
    register_renderer("3d_surface", _plotly, "_PlotlyRenderer")
    register_renderer("geometry", _plotly, "_PlotlyRenderer")

_register_defaults()
```

### 4. Beamwidth Calculator (`beamwidth.py`)

A pure function module — no dependencies on state or renderers.

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class BeamwidthResult:
    beamwidth_deg: float
    beam_center_deg: float
    directivity_dbi: float
    warning: Optional[str] = None  # Set when resolution insufficient

def compute_beamwidth(
    angles_deg: list[float],
    gains_dbi: list[float],
    threshold_db: float,
) -> BeamwidthResult:
    """Compute beamwidth from a 1D gain cut.
    
    Algorithm:
    1. Find the peak gain and its angle (beam_center).
    2. Walk left/right from peak to find where gain drops below peak - threshold_db.
    3. Interpolate linearly between adjacent samples to find crossing angles.
    4. Beamwidth = right_crossing - left_crossing.
    
    Edge cases:
    - If main lobe is narrower than angular step: return step as beamwidth + warning.
    - If threshold crossings can't be found on both sides: raise ValueError.
    """
```

### 5. Optimizer Engine (`optimizer.py`)

```python
from dataclasses import dataclass
from typing import Callable, Optional

@dataclass
class OptimizationResult:
    optimal_value: float
    achieved_metric: float
    iterations: int
    converged: bool
    all_failed: bool = False
    warnings: list[str]  # iteration indices where simulation failed

def golden_section_search(
    objective: Callable[[float], float],
    a: float,
    b: float,
    tolerance: float,
    max_iterations: int,
    penalty_value: float = 999.0,
) -> OptimizationResult:
    """Golden section search over [a, b].
    
    The objective function is called with parameter values and returns
    the metric to minimize. The caller negates gain for maximization.
    
    Convergence: stops when (b - a) < tolerance or max_iterations reached.
    Failed evaluations receive the penalty_value and a warning is recorded.
    If ALL evaluations fail, all_failed is set to True.
    """
```

The optimizer orchestration lives in `model_manager.py`:

```python
def optimize_antenna(validated_input, state) -> dict:
    """Orchestrates the optimization loop.
    
    1. Validates wire_index and property exist
    2. Defines objective function that:
       a. Modifies the wire parameter on the model
       b. Rebuilds PyNEC context
       c. Runs simulation at target frequency
       d. Evaluates metric (SWR, gain, or impedance distance)
       e. Returns metric value (or penalty on failure)
    3. Calls golden_section_search with bounds and tolerance
    4. If ALL evaluations failed: returns error response
    5. Sets model to optimal value state
    6. Computes goal_satisfied from threshold (if provided):
       - min_swr: achieved_metric <= threshold
       - max_gain: achieved_metric >= threshold
       - target_impedance: achieved_metric <= threshold
       - If no threshold provided: goal_satisfied = None
    7. Returns result with goal_satisfied field
    """
```

**Gain evaluation:** The `_get_max_gain_from_state()` helper uses `rp.get_gain_tot()` to retrieve the full n_theta × n_phi gain array. This ensures maxima at any phi angle are considered, not just phi=0. A coarse 10-degree resolution is used for speed during optimization iterations.

### 7. New Pydantic Input Models (`models.py` additions)

```python
class GetBeamwidthInput(BaseModel):
    frequency_mhz: float       # required, positive
    plane: str = "both"        # "E", "H", or "both"
    threshold_db: float = 3.0  # > 0.0 and <= 40.0

    @field_validator("frequency_mhz")
    def freq_positive(cls, v): ...

    @field_validator("plane")
    def plane_valid(cls, v): ...

    @field_validator("threshold_db")
    def threshold_valid(cls, v): ...

class PlotImpedanceInput(BaseModel):
    plot_type: str             # "swr_vs_freq", "smith_chart", "z_vs_freq"
    format: str = "svg"        # "svg" or "png"
    reference_impedance: float = 50.0  # positive

    @field_validator("plot_type")
    def plot_type_valid(cls, v): ...

    @field_validator("format")
    def format_valid(cls, v): ...

    @field_validator("reference_impedance")
    def ref_z_positive(cls, v): ...

class PlotRadiationPatternInput(BaseModel):
    plot_type: str             # "polar", "rectangular", "3d_surface"
    frequency_mhz: Optional[float] = None  # positive if provided
    plane: str = "both"        # "E", "H", "both" (2D only)
    format: str = "svg"        # "svg", "png" (2D only)

    @field_validator("plot_type")
    def plot_type_valid(cls, v): ...

    @field_validator("frequency_mhz")
    def freq_positive(cls, v): ...

    @field_validator("plane")
    def plane_valid(cls, v): ...

    @field_validator("format")
    def format_valid(cls, v): ...

class OptimizeAntennaParameterSpec(BaseModel):
    wire_index: int            # >= 0
    property: str              # "length", "height", "x1", "y1", "z1", "x2", "y2", "z2"
    bounds: list[float]        # exactly 2 elements, [min, max], min < max

class OptimizeAntennaTargetSpec(BaseModel):
    metric: str                # "min_swr", "max_gain", "target_impedance"
    frequency_mhz: float       # positive
    threshold: Optional[float] = None  # metric-specific: SWR > 1.0, gain any finite, distance >= 0
    target_real: Optional[float] = None   # for target_impedance
    target_imag: Optional[float] = None   # for target_impedance

    @field_validator("metric")
    def metric_valid(cls, v):
        if v not in ("min_swr", "max_gain", "target_impedance"):
            raise ValueError("metric must be one of: min_swr, max_gain, target_impedance")
        return v

    @model_validator(mode="after")
    def validate_threshold_and_targets(self):
        # Metric-specific threshold validation
        if self.threshold is not None:
            if self.metric == "min_swr" and self.threshold <= 1.0:
                raise ValueError("SWR threshold must be > 1.0")
            if self.metric == "max_gain" and not math.isfinite(self.threshold):
                raise ValueError("Gain threshold must be a finite value")
            if self.metric == "target_impedance" and self.threshold < 0.0:
                raise ValueError("Impedance distance threshold must be >= 0.0")
        # Conditional required fields for target_impedance
        if self.metric == "target_impedance":
            if self.target_real is None or self.target_imag is None:
                raise ValueError("target_real and target_imag are required when metric is target_impedance")
        return self

class OptimizeAntennaInput(BaseModel):
    parameter: OptimizeAntennaParameterSpec
    target: OptimizeAntennaTargetSpec
    tolerance: float = 0.001    # positive
    max_iterations: int = 50    # 1-500
```

### 8. Tool Handler Flow (example: `plot_impedance`)

```mermaid
sequenceDiagram
    participant Client
    participant Server as server.py
    participant Tools as tools.py
    participant Models as Pydantic
    participant MM as model_manager
    participant RF as Renderer Factory
    participant MR as MatplotlibRenderer

    Client->>Server: plot_impedance(plot_type, format, ref_z)
    Server->>Tools: plot_impedance(**kwargs)
    Tools->>Tools: Check state.has_results()
    Tools->>Models: PlotImpedanceInput(**kwargs)
    Models-->>Tools: validated input
    Tools->>MM: compute_plot_data(input, state)
    MM-->>Tools: frequencies, swr_values, etc.
    Tools->>RF: get_renderer(plot_type)
    RF-->>Tools: renderer instance
    Tools->>MR: render_swr_plot(data, format, watermark)
    MR-->>Tools: PlotResult2D(bytes, mime, w, h)
    Tools-->>Server: success_response(image_base64, mime_type, dimensions)
    Server-->>Client: response envelope
```

### 9. Optimizer Flow

```mermaid
sequenceDiagram
    participant Tools as tools.py
    participant MM as model_manager
    participant OPT as optimizer.py
    participant PyNEC as PyNEC Engine

    Tools->>MM: optimize_antenna(input, state)
    MM->>MM: Validate wire_index, build objective fn
    MM->>OPT: golden_section_search(objective, a, b, tol, max_iter)
    loop Each evaluation
        OPT->>MM: objective(param_value)
        MM->>MM: Modify wire parameter
        MM->>MM: Rebuild PyNEC context
        MM->>PyNEC: fr_card + rp_card or get_impedance
        PyNEC-->>MM: simulation result
        MM-->>OPT: metric value (or penalty on failure)
    end
    OPT-->>MM: OptimizationResult
    MM->>MM: Set model to optimal parameter value
    MM-->>Tools: success_response(result)
```

## Data Models

### Beamwidth Response

```json
{
  "success": true,
  "data": {
    "frequency_mhz": 146.0,
    "e_plane": {
      "beamwidth_deg": 78.3,
      "beam_center_deg": 90.0,
      "directivity_dbi": 7.8
    },
    "h_plane": {
      "beamwidth_deg": 62.1,
      "beam_center_deg": 0.0,
      "directivity_dbi": 7.8
    }
  }
}
```

### 2D Plot Response

```json
{
  "success": true,
  "data": {
    "image_base64": "PHN2ZyB4bWxucz0...",
    "mime_type": "image/svg+xml",
    "dimensions": {
      "width_px": 800,
      "height_px": 600
    }
  }
}
```

### 3D Plot Response

```json
{
  "success": true,
  "data": {
    "content": "<!DOCTYPE html><html>...",
    "content_type": "text/html"
  }
}
```

### Optimizer Response

```json
{
  "success": true,
  "data": {
    "optimal_value": 0.487,
    "achieved_metric": 1.05,
    "iterations": 23,
    "converged": true,
    "goal_satisfied": true,
    "warnings": ["Simulation failed at iteration 7"]
  }
}
```

### Internal Data Flow for Rendering

The tool layer extracts plot data from `SimulationResults` and passes it to the renderer as simple lists/arrays:

```python
# For SWR plot — tool extracts from SimulationResults:
frequencies_mhz = [pt.frequency_mhz for pt in state.simulation_results.impedance_data]
swr_values = [compute_swr(pt, ref_z) for pt in state.simulation_results.impedance_data]

# For radiation pattern — tool extracts E/H plane cuts:
e_plane_angles, e_plane_gains = extract_plane_cut(pattern_data, "E")
h_plane_angles, h_plane_gains = extract_plane_cut(pattern_data, "H")

# For 3D — tool builds the full theta×phi grid:
theta_deg = sorted(set(pt.elevation_deg for pt in pattern_data.points))
phi_deg = sorted(set(pt.azimuth_deg for pt in pattern_data.points))
gain_grid = [[get_gain(t, p, pattern_data) for p in phi_deg] for t in theta_deg]
```

### Optimizer Objective Functions

```python
def _make_swr_objective(state, wire_index, prop, freq_mhz):
    """Returns objective function for min_swr metric."""
    def objective(param_value: float) -> float:
        _modify_wire(state, wire_index, prop, param_value)
        try:
            _rebuild_and_simulate(state, freq_mhz)
            swr = _compute_swr_at_freq(state, freq_mhz)
            return swr
        except Exception:
            return 999.0  # penalty
    return objective

def _make_gain_objective(state, wire_index, prop, freq_mhz):
    """Returns objective function for max_gain metric."""
    def objective(param_value: float) -> float:
        _modify_wire(state, wire_index, prop, param_value)
        try:
            _rebuild_and_simulate(state, freq_mhz)
            gain = _get_max_gain(state, freq_mhz)
            return -gain  # negate for minimization
        except Exception:
            return 999.0  # penalty (high value when minimizing)
    return objective

def _make_impedance_objective(state, wire_index, prop, freq_mhz, target_r, target_x):
    """Returns objective function for target_impedance metric."""
    def objective(param_value: float) -> float:
        _modify_wire(state, wire_index, prop, param_value)
        try:
            _rebuild_and_simulate(state, freq_mhz)
            r, x = _get_impedance_at_freq(state, freq_mhz)
            return math.sqrt((r - target_r)**2 + (x - target_x)**2)
        except Exception:
            return 999999.0  # penalty
    return objective
```

### 10. Geometry Visualization (`plot_geometry` tool handler)

The `plot_geometry` tool renders the antenna wire structure as an interactive 3D HTML visualization, reusing the existing PlotlyRenderer through the PlotRenderer protocol.

**Tool Handler Flow:**

```python
def plot_geometry(state, watermark_config) -> dict:
    """Generate a 3D visualization of the antenna wire geometry.
    
    1. Check precondition: model must exist
    2. Extract wire coordinates, source locations, ground type from state
    3. Compute feed point positions (midpoint of source segment on each wire)
    4. Call renderer factory: get_renderer("geometry")
    5. renderer.render_geometry(wires, sources, ground_type, watermark)
    6. Return response with html_content and content_type
    """
```

**PlotlyRenderer `render_geometry` implementation:**

- Render each wire as a 3D line trace (Scatter3d, mode="lines") with wire radius indicated by line width
- Render feed points as colored markers (Scatter3d, mode="markers") at the source segment position
- If ground_type is "perfect" or "real", render a semi-transparent Surface at z=0
- Include labeled X, Y, Z axes with tick marks in meters
- Interactive camera: rotation, zoom, pan (same as 3D radiation pattern)
- Self-contained HTML with embedded Plotly.js (no CDN)
- Apply watermark as fixed-position HTML overlay if configured

**Renderer Registration:**

The factory registers `PlotlyRenderer` for the `"geometry"` plot type alongside `"3d_surface"`:

```python
register_renderer("3d_surface", PlotlyRenderer)
register_renderer("geometry", PlotlyRenderer)
```

**Feed Point Position Calculation:**

For each source definition `{wire_index, segment_index}`, the feed point 3D position is computed by linear interpolation along the wire:

```python
def _compute_feed_position(wire, segment_index):
    """Compute 3D position of a segment on a wire."""
    total_segments = wire["segments"]
    t = (segment_index - 0.5) / total_segments  # center of segment
    x = wire["x1"] + t * (wire["x2"] - wire["x1"])
    y = wire["y1"] + t * (wire["y2"] - wire["y1"])
    z = wire["z1"] + t * (wire["z2"] - wire["z1"])
    return (x, y, z)
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Beamwidth Computation Correctness

*For any* radiation pattern consisting of angles and gains with an identifiable main lobe, and *for any* threshold_db in (0, 40], the computed beamwidth SHALL equal the angular width between the two points where gain equals (peak_gain - threshold_db), found by linear interpolation between adjacent samples. When the main lobe is narrower than the angular step between samples, the returned beamwidth SHALL equal the angular step and a warning SHALL be present.

**Validates: Requirements 1.1, 1.7**

### Property 2: Beamwidth Input Validation

*For any* threshold_db value, the system SHALL accept it if and only if 0 < threshold_db ≤ 40. *For any* plane parameter value, the system SHALL accept it if and only if it is one of "E", "H", or "both". All other values SHALL produce an error response identifying the accepted values/range.

**Validates: Requirements 1.3, 1.10, 1.11**

### Property 3: Frequency Auto-Selection

*For any* simulation results containing exactly one frequency and a tool call omitting the frequency_mhz parameter, the system SHALL use that single frequency. *For any* simulation results containing multiple frequencies and a tool call omitting frequency_mhz, the system SHALL return an error listing available frequencies. *For any* frequency_mhz that matches an available frequency, the system SHALL select it. *For any* frequency_mhz that does not match, the system SHALL return an error.

**Validates: Requirements 3.3, 4.6, 1.6**

### Property 4: 2D Plot Response Structure

*For any* successful 2D plot operation (plot_impedance or plot_radiation_pattern with polar/rectangular), the response data SHALL contain: `image_base64` (a non-empty string of valid base64 characters), `mime_type` (either "image/svg+xml" or "image/png" matching the requested format), and `dimensions` (object with `width_px` and `height_px` as positive integers).

**Validates: Requirements 2.5, 3.8, 7.9**

### Property 5: 3D Plot Response Structure

*For any* successful 3D surface plot operation, the response data SHALL contain: `content` (a non-empty HTML string) and `content_type` (the string "text/html").

**Validates: Requirements 4.5, 5.3, 7.10**

### Property 6: Polar Plot 40 dB Minimum Dynamic Range

*For any* polar radiation pattern plot, the radial axis SHALL span from the maximum gain value down to at least (max_gain - 40) dBi. If the data's actual dynamic range is less than 40 dB, the axis minimum SHALL be padded to enforce the 40 dB floor.

**Validates: Requirements 3.5**

### Property 7: dBi to Linear Power Gain Conversion

*For any* gain value in dBi used in the 3D surface plot, the surface radius in that direction SHALL equal 10^(gain_dbi / 10) normalized to the maximum value (so peak radius = 1.0), with a minimum display radius of 0.01 for deep nulls. This conversion SHALL be applied consistently to all points in the pattern.

**Validates: Requirements 4.2**

### Property 8: Self-Contained 3D HTML

*For any* 3D surface plot output, the HTML content SHALL contain embedded Plotly.js code (no external CDN `<script src="http...">` references) and SHALL be renderable in a browser without network access.

**Validates: Requirements 4.4**

### Property 9: Minimum Pattern Points for 3D

*For any* radiation pattern data that does not form a complete rectangular grid (at least 4 unique theta values × at least 4 unique phi values with gain at every combination), the 3D surface plot tool SHALL return an error response. *For any* pattern forming a valid rectangular grid, the tool SHALL not reject it on structural grounds.

**Validates: Requirements 4.11**

### Property 10: Renderer Factory Correctness

*For any* valid plot type string in {"swr_vs_freq", "smith_chart", "z_vs_freq", "polar", "rectangular", "3d_surface"}, the factory SHALL return a PlotRenderer instance. *For any* string not in this set, the factory SHALL raise a ValueError.

**Validates: Requirements 5.6, 5.10**

### Property 11: Renderer Statelessness

*For any* two independent datasets rendered sequentially on the same renderer instance, the output for each SHALL be identical to what would be produced if each were rendered on a freshly instantiated renderer. No prior render call SHALL influence subsequent results.

**Validates: Requirements 5.7**

### Property 12: 2D Plot Dimensions Bounded

*For any* PlotResult2D returned by a renderer, width_px and height_px SHALL each be between 200 and 4096 inclusive.

**Validates: Requirements 5.2**

### Property 13: Optimizer Convergence

*For any* unimodal objective function over a bounded interval [a, b] with a known minimum, and *for any* tolerance > 0 and sufficient max_iterations, golden section search SHALL return a result where: `optimal_value` is within `tolerance` of the true minimum location, `converged` is true, and the model is left in the state corresponding to `optimal_value`.

**Validates: Requirements 6.1, 6.7, 6.13**

### Property 14: Optimizer Input Validation

*For any* parameter specification: wire_index must be ≥ 0 and < number of wires, property must be one of the allowed strings, and bounds[0] must be strictly less than bounds[1]. *For any* tolerance, it must be positive. *For any* max_iterations, it must be an integer in [1, 500]. Invalid values SHALL produce error responses.

**Validates: Requirements 6.2, 6.4, 6.5, 6.10, 6.11**

### Property 15: Impedance Distance Metric

*For any* actual impedance (R, X) and target impedance (target_real, target_imag), the optimizer's metric value for "target_impedance" SHALL equal sqrt((R - target_real)² + (X - target_imag)²).

**Validates: Requirements 6.3**

### Property 16: Optimizer Non-Convergence Returns Best

*For any* optimization run that reaches max_iterations before the interval narrows below tolerance, the result SHALL have `converged` set to false, `iterations` equal to max_iterations, and `optimal_value` / `achieved_metric` reflecting the best point found during the search.

**Validates: Requirements 6.8**

### Property 17: Optimizer Penalty Values on Failure

*For any* simulation evaluation that raises an exception during optimization, the objective SHALL use the penalty value: 999.0 for "min_swr", -999.0 for "max_gain" (since gain is negated for minimization, this corresponds to +999.0 in the objective), or 999999.0 for "target_impedance". The failure iteration SHALL be recorded in the warnings array.

**Validates: Requirements 6.12**

### Property 18: Optimizer Goal Satisfaction

*For any* optimization result where a `threshold` was provided in the target specification: `goal_satisfied` SHALL be `true` if and only if the metric-specific comparison succeeds (for `"min_swr"`: achieved_metric ≤ threshold; for `"max_gain"`: achieved_metric ≥ threshold; for `"target_impedance"`: achieved_metric ≤ threshold). *For any* optimization result where `threshold` was not provided (None): `goal_satisfied` SHALL be `null`. *For any* threshold value that violates metric-specific domain rules (SWR ≤ 1.0, impedance distance < 0): validation SHALL reject the input before optimization begins.

**Validates: Requirements 6.3, 6.7**

### Property 19: Watermark Presence Controlled by Configuration

*For any* plot rendered with a WatermarkConfig, the output SHALL contain the watermark content (text string appears in SVG/HTML, or image element appears). *For any* plot rendered without WatermarkConfig (None), the output SHALL NOT contain watermark elements.

**Validates: Requirements 8.1, 8.8**

### Property 20: Watermark Text XOR Image

*For any* WatermarkConfig, exactly one of `text` or `image_base64` must be non-None. Configurations with both set or neither set SHALL be rejected.

**Validates: Requirements 8.2**

### Property 21: Watermark Opacity Validation

*For any* WatermarkConfig opacity value, the system SHALL accept it if and only if 0.05 ≤ opacity ≤ 0.5. Values outside this range SHALL be rejected.

**Validates: Requirements 8.3**

### Property 22: Watermark Image Scaling

*For any* image watermark applied to a plot with dimensions (W, H), the rendered watermark image SHALL be scaled to at most 15% of min(W, H) in its largest dimension, preserving aspect ratio.

**Validates: Requirements 8.6**

### Property 23: 3D Watermark as Fixed Overlay

*For any* 3D surface plot with watermark configured, the watermark SHALL be rendered as a fixed-position HTML overlay element (CSS `position: fixed` or `absolute`), not as a Plotly trace or 3D annotation within the scene.

**Validates: Requirements 8.10**

### Property 24: Geometry Visualization Wire Fidelity

*For any* antenna model with N wires, the geometry visualization SHALL render exactly N line segments, each connecting the wire's (x1,y1,z1) to (x2,y2,z2) coordinates. *For any* model with M excitation sources, the visualization SHALL render exactly M feed point markers. *For any* model with ground type "perfect" or "real", a ground plane element SHALL be present in the output; for "free_space" or no ground, no ground plane element SHALL be present.

**Validates: Requirements 9.2, 9.3, 9.5**

## Error Handling

### Error Categories

| Category | Trigger | Response |
|----------|---------|----------|
| **No model** | `optimize_antenna` or tool requiring model called with no model | `error_response("No antenna model exists. Call create_antenna_model first.")` |
| **No model (geometry)** | `plot_geometry` called with no model | `error_response("No antenna model exists. Call create_antenna_model first.")` |
| **No results** | `get_beamwidth`, `plot_impedance`, `plot_radiation_pattern` called without simulation results | `error_response("No simulation results available. Call run_simulation first.")` |
| **No pattern data** | `get_beamwidth` or `plot_radiation_pattern` called when radiation pattern has not been generated for the requested frequency | `error_response("No radiation pattern data for {freq} MHz. Call get_radiation_pattern first.")` |
| **Frequency not found** | Requested frequency not in simulation results | `error_response("Frequency {freq} MHz not found. Available: [...]")` |
| **Insufficient data** | Fewer than 2 frequency points for impedance plot, or pattern data does not form a complete rectangular grid for 3D | `error_response("At least {N} {items} required for {operation}.")` |
| **No main lobe** | Beamwidth cannot be determined (uniform gain / no threshold crossings) | `error_response("Beamwidth cannot be determined: no identifiable main lobe.")` |
| **Invalid parameter** | Pydantic rejects input (bad plane, threshold, plot_type, etc.) | `error_response(str(validation_error))` |
| **Invalid wire index** | wire_index out of range for optimization | `error_response("Wire index {i} is invalid. Model has {n} wires (valid range: 0-{n-1}).")` |
| **Invalid bounds** | Optimizer bounds where min ≥ max | `error_response("Invalid bounds: lower bound must be strictly less than upper bound.")` |
| **All simulations failed** | Every optimizer iteration produced a solver error | `error_response("Optimization failed: no valid simulation results obtained within bounds.")` |
| **Renderer error** | Exception during plot rendering | `error_response("Rendering failed for {plot_type}: {error_message}")` |
| **No renderer** | Factory cannot find renderer for plot type | `error_response("No renderer registered for plot type: {type}")` |
| **Invalid watermark config** | Both text and image set, or opacity out of range | `error_response("Invalid watermark configuration: {detail}")` |

### Error Propagation Strategy

All errors follow the existing pattern:
1. **Pydantic validation** catches type/range/constraint errors before logic executes
2. **Precondition checks** verify state (has_model, has_results) before computation
3. **Domain logic** catches specific failure modes (no main lobe, all sims failed)
4. **Renderer exceptions** are caught at the tool layer and wrapped in error_response
5. **PyNEC solver errors** during optimization get penalty values (not error responses)

### Optimizer-Specific Error Handling

The optimizer treats simulation failures as "bad evaluations" rather than fatal errors:
- A single failed simulation → penalty value used, search continues, warning recorded
- ALL simulations failed → fatal error, returns error_response
- This allows the optimizer to navigate around regions where the geometry is degenerate

### Renderer Error Isolation

Renderer exceptions never crash the server:
```python
try:
    result = renderer.render_swr_plot(data, format, watermark)
except Exception as e:
    return error_response(f"Rendering failed for swr_vs_freq: {str(e)}")
```

## Testing Strategy

### Testing Framework

- **Unit tests**: `pytest` with standard assertions
- **Property-based tests**: `hypothesis` library (Python PBT, already in project with 314 existing tests)
- **Mocking**: `unittest.mock` for isolating PyNEC calls and renderer internals

### Property-Based Testing Configuration

Each property test runs a minimum of 100 iterations using Hypothesis. Tests are tagged with their corresponding design property:

```python
# Feature: analysis-visualization, Property 1: Beamwidth computation correctness
@given(
    angles=sorted_angles_strategy(),
    gains=gain_pattern_with_lobe_strategy(),
    threshold=st.floats(min_value=0.1, max_value=40.0),
)
@settings(max_examples=100)
def test_beamwidth_computation_correctness(angles, gains, threshold):
    ...
```

### Dual Testing Approach

- **Property tests** verify universal properties (22 properties above) across randomly generated inputs
- **Unit tests** verify specific examples, integration points, and edge cases
- Together they provide comprehensive coverage: property tests find corner cases through randomization, unit tests anchor expected behavior with concrete examples

### Test Layers

| Layer | What's Tested | Approach |
|-------|--------------|----------|
| **Beamwidth math** | Pure computation (interpolation, threshold finding) | Property tests (Props 1, 2) |
| **Frequency selection** | Auto-select / error logic | Property tests (Prop 3) |
| **Renderer protocol** | Factory, statelessness, output structure | Property tests (Props 4, 5, 10, 11, 12) |
| **Polar/3D constraints** | 40 dB range, power gain conversion, self-contained HTML | Property tests (Props 6, 7, 8, 9) |
| **Optimizer core** | Convergence, penalties, final state | Property tests (Props 13-17) |
| **Watermark** | Config validation, presence/absence | Property tests (Props 18-22) |
| **Integration** | End-to-end tool calls with real PyNEC | Example-based tests |
| **Rendering output** | Visual correctness (axes, labels, colors) | Example-based integration tests |

### Key Test Strategies

**Pure function properties (Props 1, 7, 15):** Test mathematical computations (beamwidth interpolation, dBi conversion, impedance distance) with generated inputs. No renderer or PyNEC dependency.

**Optimizer properties (Props 13, 16, 17):** Use synthetic objective functions (quadratics, parabolas) to verify convergence behavior without running actual NEC simulations. Mock the simulation step.

**Renderer properties (Props 4, 5, 6, 8, 10-12):** Use real renderer instances with synthetic data (generated impedance/pattern arrays). Verify output structure and constraints.

**Watermark properties (Props 18-22):** Generate random watermark configs and plot data. Verify watermark presence/absence in output.

### Test Generators (Hypothesis Strategies)

```python
@st.composite
def gain_pattern_with_lobe(draw):
    """Generate angles + gains with an identifiable main lobe."""

@st.composite  
def valid_impedance_data(draw, min_points=2):
    """Generate lists of (frequency, resistance, reactance) tuples."""

@st.composite
def valid_pattern_data(draw, min_points=16):
    """Generate theta/phi/gain grid for radiation patterns."""

@st.composite
def unimodal_objective(draw):
    """Generate a quadratic objective function with known minimum."""

@st.composite
def valid_watermark_config(draw):
    """Generate valid WatermarkConfig with text or image."""

@st.composite
def invalid_watermark_config(draw):
    """Generate WatermarkConfig that violates constraints."""
```

### Test File Organization

```
tests/
├── test_beamwidth.py              # Properties 1, 2, 3 + edge cases (8 PBT + 6 unit)
├── test_plot_impedance.py         # Properties 4, 12 for impedance plots (4 PBT + 8 unit)
├── test_plot_pattern.py           # Properties 4, 6 for pattern plots (4 PBT + 6 unit)
├── test_plot_3d.py                # Properties 5, 7, 8, 9 (6 PBT + 4 unit)
├── test_renderer_protocol.py      # Properties 10, 11, 12 (4 PBT + 4 unit)
├── test_optimizer.py              # Properties 13, 14, 15, 16, 17 (8 PBT + 6 unit)
├── test_watermark.py              # Properties 18, 19, 20, 21, 22 (8 PBT + 5 unit)
├── test_tool_integration.py       # End-to-end with real PyNEC (12 unit)
└── conftest.py                    # Shared fixtures, custom strategies
```

**Estimated totals: ~42 property-based tests + ~51 unit/integration tests = ~93 new tests**

### Dependencies

| Package | Purpose | Version Strategy |
|---------|---------|-----------------|
| matplotlib | 2D plot rendering (SVG/PNG) | Pin to ≥ 3.7 |
| plotly | 3D surface rendering (HTML) | Pin to ≥ 5.15 |
| kaleido | Plotly static image export (unused here, but for future) | Not required |
| hypothesis | Property-based testing | Already present |
| pytest | Test runner | Already present |

**No scipy** — optimizer is built from scratch using golden section search.
