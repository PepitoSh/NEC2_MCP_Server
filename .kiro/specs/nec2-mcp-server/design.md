# Design Document: NEC2 MCP Server

## Overview

This document describes the technical design for an MCP (Model Context Protocol) server that wraps the NEC2 electromagnetic simulation engine. The server exposes eleven tools over stdio transport using the FastMCP Python framework:

**Core tools (Phase 1):**
- `create_antenna_model` — Define wire antenna geometry, sources, loads, and ground
- `run_simulation` — Execute the NEC2 solver at specified frequencies
- `get_radiation_pattern` — Extract far-field gain data
- `get_impedance` — Retrieve impedance/SWR/bandwidth data

**Persistence tools (Phase 1.5):**
- `save_model` — Serialize current model to native JSON or NEC card deck format
- `load_model` — Load a model from native JSON or NEC card deck content

**Analysis and visualization tools (Phase 2):**
- `get_beamwidth` — Compute beamwidth from existing radiation pattern data
- `plot_impedance` — Generate SWR/Smith chart/impedance plots (SVG/PNG)
- `plot_radiation_pattern` — Generate 2D polar/rectangular or 3D surface pattern plots
- `plot_geometry` — Visualize antenna wire structure in interactive 3D
- `optimize_antenna` — Iteratively tune one parameter against a target metric

The server follows a stateful single-model architecture: one antenna model is held in memory at a time, and simulation results are associated with that model until replaced. All tool responses use a consistent JSON envelope with structured units.

### Key Design Decisions

1. **FastMCP over raw MCP SDK** — FastMCP provides decorator-based tool registration, automatic JSON Schema generation from type hints, and built-in stdio transport. This eliminates protocol boilerplate.
2. **PyNEC C++ wrapper (not necpp C wrapper)** — The `PyNEC` module wraps the C++ API via `nec_context`, providing an object-oriented interface with geometry builders, card-based configuration, and result accessors.
3. **Pydantic models for validation** — Input parameters are validated using Pydantic models, giving automatic type coercion, constraint checking, and clear error messages.
4. **Single in-memory model** — The server holds one `AntennaModel` at a time. This matches the NEC2 execution model (one geometry context per simulation) and keeps memory usage predictable.
5. **No server-side file I/O** — All persistence is content-based: save returns serialized content in the response, load accepts content as input. No files are written to disk.
6. **PlotRenderer as strict boundary** — A Python Protocol defines the interface for all plot types. Concrete renderers (matplotlib, Plotly) implement this protocol. Tools obtain renderers via a factory with lazy imports — rendering libraries are not loaded until the first plot is requested.
7. **No scipy for optimizer** — Golden section search is implemented directly. The search interval contracts until tolerance is met or max_iterations is reached.
8. **Optimizer leaves model in optimal state** — After convergence (or max_iterations), the model is set to the best parameter value found.

## Architecture

```mermaid
graph TD
    Client[MCP Client] -->|stdio JSON-RPC| Server[FastMCP Server]
    Server --> Tools[Tool Handlers - tools.py]
    Tools --> Validation[Pydantic Validation Layer - models.py]
    Tools --> RF[Renderer Factory - renderers/]
    RF -->|lazy import| MR[MatplotlibRenderer]
    RF -->|lazy import| PR[PlotlyRenderer]
    Validation --> MM[Model Manager]
    MM --> PyNEC[PyNEC / nec2++ Engine]
    MM --> State[Server State]
    MM --> NS[Native Serializer]
    MM --> NF[NEC Formatter/Parser]
    MM --> OPT[Optimizer Engine]
    Tools --> BW[Beamwidth Calculator]
    State -->|holds| AM[Antenna Model + Context]
    State -->|holds| SR[Simulation Results]
    State -->|holds| MI[Model Input - for serialization]

    subgraph Persistence Layer
        NS
        NF
    end

    subgraph Rendering Layer
        RF
        MR
        PR
    end
```

### Layer Responsibilities

| Layer | Responsibility |
|-------|---------------|
| **FastMCP Server** (`server.py`) | MCP protocol handling, stdio transport, tool registration, watermark config from env |
| **Tool Handlers** (`tools.py`) | Validate input, check preconditions, delegate to model_manager or renderers via factory, format response envelopes |
| **Validation Layer** (`models.py`) | Pydantic models enforce constraints from requirements (wire counts, frequency bounds, angular ranges, optimizer parameters) |
| **Model Manager** (`model_manager.py`) | Translates validated inputs into PyNEC API calls, manages state transitions, orchestrates save/load and optimization |
| **PyNEC Engine** | Executes NEC2 method-of-moments solver, returns raw results |
| **Server State** (`state.py`) | Holds current antenna model context, model metadata, model input, simulation results, and persistence metadata; enforces lifecycle rules |
| **Native Serializer** (`native_serializer.py`) | Schema-versioned JSON serialization/deserialization for database/RAG workflows |
| **NEC Formatter/Parser** (`nec_formatter.py`, `nec_parser.py`) | NEC card deck export/import for external tool interop |
| **Renderer Factory** (`renderers/__init__.py`) | Maps plot type → renderer class via lazy imports. Single point of renderer configuration. |
| **PlotRenderer Protocol** (`renderers/protocol.py`) | Defines the contract for all 7 plot methods. Tools depend only on this. |
| **MatplotlibRenderer** (`renderers/matplotlib_renderer.py`) | Implements 2D plots (SWR, Smith, Z, polar, rectangular) producing SVG/PNG bytes |
| **PlotlyRenderer** (`renderers/plotly_renderer.py`) | Implements 3D surface and geometry plots producing self-contained HTML |
| **Beamwidth Calculator** (`beamwidth.py`) | Pure function: pattern data → beamwidth results (interpolation at threshold crossings) |
| **Optimizer Engine** (`optimizer.py`) | Golden section search: iterates simulate-evaluate-narrow loop |
| **Response Formatter** (`response.py`) | Provides consistent `success_response()` / `error_response()` envelope helpers |
| **Watermark Config** (`renderers/watermark.py`) | Pydantic-validated server-level watermark configuration |

## Module Layout

```
src/nec2_mcp_server/
├── server.py               (FastMCP entry point, tool registration, watermark config)
├── tools.py                (11 tool handlers: validation, preconditions, renderer dispatch)
├── model_manager.py        (PyNEC translation, simulation, save/load, optimizer orchestration)
├── models.py               (Pydantic input models, internal result dataclasses)
├── state.py                (ServerState dataclass, lifecycle enforcement)
├── response.py             (success_response / error_response envelope helpers)
├── native_serializer.py    (Native JSON format: serialize/deserialize)
├── nec_formatter.py        (NEC card deck export)
├── nec_parser.py           (NEC card deck import with tolerance/error collection)
├── beamwidth.py            (Pure beamwidth computation with interpolation)
├── optimizer.py            (Golden section search, no scipy dependency)
└── renderers/
    ├── __init__.py         (Lazy factory: register_renderer, get_renderer)
    ├── protocol.py         (PlotRenderer Protocol, PlotResult2D, PlotResult3D)
    ├── matplotlib_renderer.py  (2D SVG/PNG: SWR, Smith, Z, polar, rectangular)
    ├── plotly_renderer.py      (3D HTML: radiation surface, wire geometry)
    └── watermark.py        (WatermarkConfig Pydantic model)
```

## Components and Interfaces

### 1. Server Entry Point (`server.py`)

```python
from fastmcp import FastMCP

mcp = FastMCP(name="nec2-antenna-sim")

# Registers all 11 tools via @mcp.tool decorators
# Reads NEC2_WATERMARK_* environment variables for plot watermarking
# Validates PyNEC import at startup (exit 1 if missing)

if __name__ == "__main__":
    mcp.run()  # stdio transport by default
```

### 2. Server State (`state.py`)

```python
@dataclass
class ServerState:
    context: Optional[nec_context] = None       # PyNEC simulation context
    model_metadata: Optional[ModelMetadata] = None
    simulation_results: Optional[SimulationResults] = None
    rp_call_count: int = 0                      # Tracks rp_card call index
    model_input: Optional[CreateAntennaModelInput] = None  # For serialization
    native_metadata: Optional[dict] = None      # Metadata from native load/save
    comments: Optional[list[str]] = None        # Comments from NEC import

    def has_model(self) -> bool: ...
    def has_results(self) -> bool: ...
    def replace_model(self, ctx, metadata, model_input=None): ...
    def store_results(self, results): ...
    def clear_results(self): ...
```

State transitions:
- `create_antenna_model` → sets `context` + `model_metadata` + `model_input`, clears everything else
- `load_model` → same as create (atomic: old state preserved on parse/validation failure)
- `run_simulation` → sets `simulation_results`
- `get_radiation_pattern` / `get_impedance` → reads `simulation_results` (error if None)
- `save_model` → reads `model_input` + `simulation_results` (does not modify state)
- `get_beamwidth` → reads `simulation_results.radiation_patterns` (error if None)
- `plot_*` → reads `simulation_results` (error if None)
- `optimize_antenna` → modifies model to optimal state, clears results after each iteration

### 3. Tool Interfaces (all 11 tools)

#### Core Tools

**`create_antenna_model`** — Validates wires/sources/loads/ground, builds PyNEC context, stores in state. Replaces any existing model.

**`run_simulation`** — Validates frequency spec (single, list, or sweep), solves each frequency individually via fr_card+rp_card pairs. Stores impedance results.

**`get_radiation_pattern`** — Configures RP card with requested angular ranges, extracts gain data from PyNEC, computes max gain direction and front-to-back ratio.

**`get_impedance`** — Extracts impedance data, calculates SWR for each frequency, identifies min-SWR frequency and 2:1 bandwidth.

#### Persistence Tools

**`save_model`** — Serializes current model to native JSON (with optional metadata and simulation results) or NEC card deck format. Returns content in response.

**`load_model`** — Parses native JSON or NEC card deck content, validates, rebuilds model. Atomic: on failure, previous state is preserved.

#### Analysis and Visualization Tools

**`get_beamwidth`** — Pure computation: extracts E/H plane cuts from stored pattern data, finds threshold crossings with linear interpolation.

**`plot_impedance`** — Obtains renderer via factory, passes computed plot data, returns base64-encoded image or error.

**`plot_radiation_pattern`** — For 2D (polar/rectangular): extracts plane cuts, renders via matplotlib. For 3D: builds theta×phi grid, renders via Plotly as self-contained HTML.

**`plot_geometry`** — Extracts wire coordinates and feed points from model, renders interactive 3D via Plotly.

**`optimize_antenna`** — Validates wire_index/property/bounds, builds objective function, runs golden section search, restores model to optimal state, computes goal_satisfied.

### 4. Renderer Factory (`renderers/__init__.py`)

The factory uses lazy imports: renderer module paths and class names are registered at package import, but the actual matplotlib/plotly imports only happen when `get_renderer()` is first called for a given plot type.

```python
# Registry stores string paths, not class references
_RENDERER_PATHS: dict[str, tuple[str, str]] = {}  # plot_type -> (module, class_name)
_instances: dict[str, PlotRenderer] = {}           # cached instances

def register_renderer(plot_type: str, module_path: str, class_name: str) -> None: ...
def get_renderer(plot_type: str) -> PlotRenderer: ...

# Default registrations (no imports happen here):
# "swr_vs_freq", "smith_chart", "z_vs_freq", "polar", "rectangular" -> MatplotlibRenderer
# "3d_surface", "geometry" -> PlotlyRenderer
```

### 5. Optimizer Engine (`optimizer.py`)

Pure function module implementing golden section search. No PyNEC or state dependencies — the objective function closure handles model rebuilding.

```python
def golden_section_search(
    objective: Callable[[float], float],
    a: float, b: float,
    tolerance: float,
    max_iterations: int,
    penalty_value: float = 999.0,
) -> OptimizationResult: ...
```

The optimizer orchestration lives in `model_manager.py`:
- Builds a closure that modifies the wire, rebuilds the PyNEC context, simulates, and evaluates the metric
- Uses `get_gain_tot()` for max-gain evaluation (full n_theta × n_phi array)
- Returns error if ALL evaluations fail (stricter than penalty-only behavior)
- Leaves model in optimal state on success

## Data Models

### Internal Domain Models

```python
@dataclass
class ModelMetadata:
    wire_count: int
    source_count: int
    load_count: int
    ground_type: str
    total_segments: int

@dataclass
class SimulationResults:
    frequencies_mhz: List[float]
    impedance_data: List[ImpedancePoint]
    has_radiation_pattern: bool
    radiation_patterns: Dict[float, RadiationPatternData]

@dataclass
class ImpedancePoint:
    frequency_mhz: float
    resistance_ohms: float
    reactance_ohms: float

@dataclass
class RadiationPatternPoint:
    azimuth_deg: float
    elevation_deg: float
    gain_dbi: float

@dataclass
class RadiationPatternData:
    points: List[RadiationPatternPoint]
    max_gain_dbi: float
    max_gain_azimuth_deg: float
    max_gain_elevation_deg: float
    front_to_back_ratio_db: Optional[float]
```

### PyNEC API Mapping

| Domain Concept | PyNEC Call | Notes |
|---|---|---|
| Add wire | `geo.wire(tag, segments, x1, y1, z1, x2, y2, z2, radius, 1.0, 1.0)` | Tags are 1-based (wire_index + 1) |
| Complete geometry | `context.geometry_complete(ground_flag)` | 0 = free space, 1 = ground present |
| Free-space ground | `context.gn_card(-1, 0, 0, 0, 0, 0, 0, 0)` | |
| Perfect ground | `context.gn_card(1, 0, 0, 0, 0, 0, 0, 0)` | |
| Real ground (Sommerfeld) | `context.gn_card(2, 0, dielectric, conductivity, 0, 0, 0, 0)` | |
| Voltage source | `context.ex_card(0, wire_tag, segment, 0, v_real, v_imag, 0.0, 0.0, 0.0, 0.0)` | 10 args total |
| Series RLC load | `context.ld_card(0, wire_tag, seg_start, seg_end, R, L, C)` | |
| Set frequency | `context.fr_card(0, 1, freq_mhz, 0)` | One call per frequency (no native sweep) |
| Request radiation pattern | `context.rp_card(calc_mode, n_theta, n_phi, ...)` | 13 args total |
| Get radiation pattern | `context.get_radiation_pattern(index)` | Each rp_card appends at next index |
| Get total gain array | `rp.get_gain_tot()` | Flat numpy array, n_theta × n_phi, phi varies fastest |
| Get impedance | `context.get_input_parameters(index).get_impedance()` | Returns list of complex numbers |

**Critical PyNEC notes:**
- `get_gain()` returns only n_theta values at phi=0 — insufficient for full patterns. Always use `get_gain_tot()`.
- Each `rp_card()` call appends results at an incrementing index. The server tracks `rp_call_count` in ServerState (resets on model replacement).
- Native sweep mode is not used — all frequencies solved individually to avoid mislabeling.

## Response Envelope

All tool responses:

```python
# Success
{"success": True, "data": { ... }}

# Failure
{"success": False, "error": "Human-readable message"}
```

## Error Handling

| Category | Trigger | Response |
|----------|---------|----------|
| **Validation Error** | Invalid input parameters | `{"success": false, "error": "<field>: <constraint>"}` |
| **Precondition Error** | Wrong state (no model, no results) | `{"success": false, "error": "No antenna model exists..."}` |
| **Solver Error** | NEC2 engine failure | `{"success": false, "error": "NEC2 solver error: <message>"}` |
| **Renderer Error** | Plot generation failure | `{"success": false, "error": "Plot generation failed: <message>"}` |
| **Startup Error** | PyNEC not importable | stderr message + exit(1) |

### Convergence Warnings

PyNEC's Python bindings do not expose NEC2 internal warning flags. The server uses a single reliable heuristic: negative resistance values indicate solver convergence failure. These are reported in the `run_simulation` response warnings array.

## Correctness Properties

### Property 1: Wire validation accepts valid and rejects invalid

*For any* wire definition, if all coordinates are finite, segments is a positive integer <= 2000, radius is positive and finite, and the wire has non-zero length, then validation SHALL accept it; otherwise validation SHALL reject it with a descriptive error.

### Property 2: Reference validation for sources and loads

*For any* antenna model with N wires where wire i has S_i segments, and *for any* source or load referencing wire index w and segment index s, validation SHALL accept if 0 <= w < N and 1 <= s <= S_w, and SHALL reject with an error otherwise.

### Property 3: Model creation preserves all wires

*For any* valid list of 1-2000 wire definitions, after calling `create_antenna_model`, the resulting model SHALL contain exactly that many wires with parameters matching the input.

### Property 4: Real ground parameter validation

*For any* ground model of type "real", validation SHALL accept if conductivity > 0 and dielectric_constant >= 1.0, and SHALL reject otherwise.

### Property 5: Frequency specification produces correct simulation points

*For any* valid frequency specification, the simulation SHALL produce results for exactly the specified frequencies.

### Property 6: Invalid frequencies are rejected

*For any* frequency that is zero or negative, empty lists, or invalid sweeps, the server SHALL return an error without executing the solver.

### Property 7: Angular range produces correct angle combinations

*For any* valid angular range, the radiation pattern output SHALL contain the correct number of data points within bounds.

### Property 8: Maximum gain correctly identified

*For any* radiation pattern, the reported max gain SHALL equal the largest gain_dbi in the array, with matching direction.

### Property 9: Front-to-back ratio conditional inclusion

Included only when the difference between max gain and opposite-direction gain is >= 3 dB.

### Property 10: SWR calculation correctness

SWR = (1 + |Gamma|) / (1 - |Gamma|) where Gamma = (Z - Z0) / (Z + Z0), always >= 1.0.

### Property 11: Minimum SWR frequency correctly identified

The reported min-SWR frequency SHALL be the frequency with the smallest SWR value.

### Property 12: 2:1 SWR bandwidth interpolation

When conditions are met, interpolated lower and upper bounds are included.

### Property 13: Model lifecycle state machine

Model replacement discards previous results. Results are preserved until next replacement.

### Property 14: Response envelope structure

Every response has "success" boolean, plus "data" or "error" field.

### Property 15: Output schema conformance

Pattern arrays have azimuth_deg, elevation_deg, gain_dbi. Impedance arrays have frequency_mhz, resistance_ohms, reactance_ohms, swr >= 1.0.

### Property 16: Save/load atomicity

Load failure preserves existing state. Successful load replaces state atomically.

### Property 17: Optimizer gain uses full phi range

The max-gain optimizer evaluates `get_gain_tot()` (full n_theta x n_phi array), ensuring maxima at any phi angle are considered.

## Testing Strategy

### Test Profiles

| Profile | Command | Scope |
|---------|---------|-------|
| Fast smoke | `pytest -m "unit and not slow"` | Deterministic unit tests, <20s |
| Standard PR | `pytest -m "not integration and not slow"` | All non-integration tests |
| Full suite | `pytest` | Everything including PBT and integration |
| PBT only | `pytest -m property` | Hypothesis property-based tests |
| Integration | `pytest -m integration` | End-to-end with real PyNEC |

### Hypothesis Profiles

- `ci`: 200 examples per test
- `dev`: 50 examples per test
- `default`: 100 examples per test

### Test Layers

| Layer | What's Tested | Approach |
|-------|--------------|----------|
| Validation | Pydantic models accept/reject correctly | Property tests with Hypothesis |
| SWR/Bandwidth Math | Pure calculation functions | Property tests verifying mathematical identities |
| State Machine | Lifecycle transitions | Property tests with random call sequences |
| Rendering | Plot output structure and statelessness | Unit + property tests |
| Optimizer | Convergence, penalties, best tracking | Unit tests with known functions |
| Serialization | Native JSON and NEC card deck round trips | Property tests |
| Integration | End-to-end tool calls with PyNEC | Example-based tests with known antennas |
