# Design Document: NEC2 MCP Server

## Overview

This document describes the technical design for an MCP (Model Context Protocol) server that wraps the NEC2 electromagnetic simulation engine. The server exposes four tools — `create_antenna_model`, `run_simulation`, `get_radiation_pattern`, and `get_impedance` — over stdio transport using the FastMCP Python framework. It uses PyNEC (Python bindings to nec2++) for in-process antenna simulation.

The server follows a stateful single-model architecture: one antenna model is held in memory at a time, and simulation results are associated with that model until replaced. All tool responses use a consistent JSON envelope with structured units.

### Key Design Decisions

1. **FastMCP over raw MCP SDK** — FastMCP provides decorator-based tool registration, automatic JSON Schema generation from type hints, and built-in stdio transport. This eliminates protocol boilerplate.
2. **PyNEC C++ wrapper (not necpp C wrapper)** — The `PyNEC` module wraps the C++ API via `nec_context`, providing an object-oriented interface with geometry builders, card-based configuration, and result accessors.
3. **Pydantic models for validation** — Input parameters are validated using Pydantic models, giving us automatic type coercion, constraint checking, and clear error messages.
4. **Single in-memory model** — The server holds one `AntennaModel` at a time. This matches the NEC2 execution model (one geometry context per simulation) and keeps memory usage predictable.

## Architecture

```mermaid
graph TD
    Client[MCP Client] -->|stdio JSON-RPC| Server[FastMCP Server]
    Server --> Tools[Tool Handlers]
    Tools --> Validation[Pydantic Validation Layer]
    Validation --> ModelMgr[Model Manager]
    ModelMgr --> PyNEC[PyNEC / nec2++ Engine]
    ModelMgr --> State[Server State]
    State -->|holds| AM[Antenna Model]
    State -->|holds| SR[Simulation Results]
```

### Layer Responsibilities

| Layer | Responsibility |
|-------|---------------|
| **FastMCP Server** | MCP protocol handling, stdio transport, tool registration |
| **Tool Handlers** | Orchestrate validation → execution → response formatting |
| **Validation Layer** | Pydantic models enforce constraints from requirements (wire counts, frequency bounds, etc.) |
| **Model Manager** | Translates validated inputs into PyNEC API calls, manages state transitions |
| **PyNEC Engine** | Executes NEC2 method-of-moments solver, returns raw results |
| **Server State** | Holds current antenna model and simulation results; enforces lifecycle rules |

## Components and Interfaces

### 1. Server Entry Point (`server.py`)

```python
from fastmcp import FastMCP

mcp = FastMCP(name="nec2-antenna-sim")

# Tool registrations via @mcp.tool decorators
# Startup validation of PyNEC import

if __name__ == "__main__":
    mcp.run()  # stdio transport by default
```

At startup, the server attempts `import PyNEC`. If this fails, it writes an error to stderr and exits with code 1 (Requirement 5.4).

### 2. Tool Interfaces

#### `create_antenna_model`

**Input Schema:**
```python
class WireDefinition(BaseModel):
    x1: float  # start point X (meters)
    y1: float  # start point Y (meters)
    z1: float  # start point Z (meters)
    x2: float  # end point X (meters)
    y2: float  # end point Y (meters)
    z2: float  # end point Z (meters)
    segments: int  # number of segments (1–2000)
    radius: float  # wire radius (meters, positive)

class ExcitationSource(BaseModel):
    wire_index: int  # 0-based index into wires list
    segment_index: int  # 1-based segment on that wire
    voltage_real: float = 1.0
    voltage_imag: float = 0.0

class LoadingElement(BaseModel):
    wire_index: int
    segment_index: int
    resistance: float = 0.0  # ohms
    inductance: float = 0.0  # henries
    capacitance: float = 0.0  # farads

class GroundModel(BaseModel):
    type: Literal["free_space", "perfect", "real"]
    conductivity: Optional[float] = None  # S/m, required if type=="real"
    dielectric_constant: Optional[float] = None  # >= 1.0, required if type=="real"

class CreateAntennaModelInput(BaseModel):
    wires: List[WireDefinition]  # 1–2000 wires
    sources: List[ExcitationSource]  # at least 1
    loads: Optional[List[LoadingElement]] = None
    ground: Optional[GroundModel] = None  # defaults to free_space
```

**Behavior:** Validates all inputs, builds a PyNEC `nec_context` with geometry and cards, stores in server state. Replaces any existing model and discards previous results.

#### `run_simulation`

**Input Schema:**
```python
class FrequencySpec(BaseModel):
    # Exactly one of these must be provided:
    single_mhz: Optional[float] = None
    list_mhz: Optional[List[float]] = None  # 1–1000 entries, non-empty
    sweep: Optional[FrequencySweep] = None

class FrequencySweep(BaseModel):
    start_mhz: float  # positive
    stop_mhz: float   # >= start_mhz
    step_mhz: float   # positive, must not produce > 1000 points
```

**Behavior:** Checks that an antenna model exists (error if not), validates frequency spec, then solves each frequency individually using fr_card + rp_card pairs. This unified approach avoids native sweep mode mislabeling when the step doesn't land exactly on stop_mhz, and ensures correct cumulative result indexing across multiple run_simulation calls on the same model. Returns impedance data (resistance and reactance per frequency) in the response alongside the summary.

#### `get_radiation_pattern`

**Input Schema:**
```python
class AngularRange(BaseModel):
    start_deg: float
    stop_deg: float
    step_deg: float  # >= 1.0

class GetRadiationPatternInput(BaseModel):
    azimuth: Optional[AngularRange] = None   # default 0–360, step 5
    elevation: Optional[AngularRange] = None  # default 0–180, step 5
    frequency_mhz: Optional[float] = None    # for multi-freq results
```

**Behavior:** Validates angular ranges, configures RP card, extracts gain data from PyNEC results, computes max gain direction and front-to-back ratio.

#### `get_impedance`

**Input Schema:**
```python
class GetImpedanceInput(BaseModel):
    reference_impedance: Optional[float] = None  # default 50 ohms, must be positive
```

**Behavior:** Extracts impedance data from simulation results, calculates SWR for each frequency, identifies minimum SWR frequency and 2:1 bandwidth if applicable.

### 3. Model Manager (`model_manager.py`)

The Model Manager translates validated domain objects into PyNEC API calls:

```mermaid
sequenceDiagram
    participant TH as Tool Handler
    participant MM as Model Manager
    participant PN as PyNEC

    TH->>MM: create_model(validated_input)
    MM->>PN: nec_context()
    MM->>PN: get_geometry()
    loop For each wire
        MM->>PN: geo.wire(tag, segments, x1,y1,z1, x2,y2,z2, radius, 1.0, 1.0)
    end
    MM->>PN: geometry_complete(ground_flag)
    MM->>PN: gn_card(type, ...)
    loop For each source
        MM->>PN: ex_card(type, wire_tag, segment, ...)
    end
    loop For each load
        MM->>PN: ld_card(type, wire_tag, segment, ...)
    end
    MM-->>TH: AntennaModel stored
```

### 4. Server State (`state.py`)

```python
@dataclass
class ServerState:
    context: Optional[nec_context] = None
    model_metadata: Optional[ModelMetadata] = None
    simulation_results: Optional[SimulationResults] = None
    rp_call_count: int = 0  # Tracks rp_card call index for correct result retrieval
    simulation_results: Optional[SimulationResults] = None
    
    def has_model(self) -> bool: ...
    def has_results(self) -> bool: ...
    def replace_model(self, ctx, metadata): ...
    def store_results(self, results): ...
    def clear_results(self): ...
```

State transitions:
- `create_antenna_model` → sets `context` + `model_metadata`, clears `simulation_results`
- `run_simulation` → sets `simulation_results`
- `get_radiation_pattern` / `get_impedance` → reads `simulation_results` (error if None)

### 5. Response Formatter (`response.py`)

All tool responses are wrapped in a consistent envelope:

```python
def success_response(data: dict) -> dict:
    return {"success": True, "data": data}

def error_response(message: str) -> dict:
    return {"success": False, "error": message}
```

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
    radiation_patterns: Dict[float, RadiationPatternData]  # keyed by freq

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

### Output JSON Structures

**Radiation Pattern Response:**
```json
{
  "success": true,
  "data": {
    "frequency_mhz": 146.0,
    "pattern": [
      {"azimuth_deg": 0.0, "elevation_deg": 0.0, "gain_dbi": -15.2},
      {"azimuth_deg": 0.0, "elevation_deg": 5.0, "gain_dbi": -12.1}
    ],
    "max_gain": {
      "gain_dbi": 2.15,
      "azimuth_deg": 0.0,
      "elevation_deg": 90.0
    },
    "front_to_back_ratio_db": 12.5
  }
}
```

**Impedance Response:**
```json
{
  "success": true,
  "data": {
    "reference_impedance_ohms": 50.0,
    "impedance": [
      {
        "frequency_mhz": 144.0,
        "resistance_ohms": 72.3,
        "reactance_ohms": -5.1,
        "swr": 1.45
      }
    ],
    "min_swr": {
      "frequency_mhz": 146.0,
      "swr": 1.02
    },
    "bandwidth_2to1_swr": {
      "lower_mhz": 143.5,
      "upper_mhz": 148.5
    }
  }
}
```

### PyNEC API Mapping

| Domain Concept | PyNEC Call | Notes |
|---|---|---|
| Add wire | `geo.wire(tag, segments, x1, y1, z1, x2, y2, z2, radius, 1.0, 1.0)` | Tags are 1-based (wire_index + 1) |
| Complete geometry | `context.geometry_complete(ground_flag)` | 0 = free space, 1 = ground present |
| Free-space ground | `context.gn_card(-1, 0, 0, 0, 0, 0, 0, 0)` | |
| Perfect ground | `context.gn_card(1, 0, 0, 0, 0, 0, 0, 0)` | |
| Real ground (Sommerfeld) | `context.gn_card(2, 0, dielectric, conductivity, 0, 0, 0, 0)` | |
| Voltage source | `context.ex_card(0, wire_tag, segment, 0, v_real, v_imag, 0.0, 0.0, 0.0, 0.0)` | 10 args total (not 11) |
| Series RLC load | `context.ld_card(0, wire_tag, seg_start, seg_end, R, L, C)` | |
| Set frequency (single) | `context.fr_card(0, 1, freq_mhz, 0)` | Used for all paths (one call per frequency) |
| Set frequency (sweep) | N/A — native sweep mode not used | All frequencies solved individually to avoid mislabeling |
| Request radiation pattern | `context.rp_card(calc_mode, n_theta, n_phi, output_format, normalization, D, A, theta0, phi0, delta_theta, delta_phi, radial_distance, gain_norm)` | 13 args total |
| Get radiation pattern | `context.get_radiation_pattern(index)` | Each rp_card appends at next index |
| Get total gain array | `rp.get_gain_tot()` | Flat numpy array, length = n_theta × n_phi, phi varies fastest |
| Get impedance | `context.get_input_parameters(index).get_impedance()` | Returns list of complex numbers |

#### PyNEC API Implementation Notes

**Discovered during implementation (not documented in PyNEC):**

1. **`ex_card` signature**: Takes 10 positional args after self, not 11. The documented C API has an extra parameter that the Python binding omits.
2. **`rp_card` signature**: Takes exactly 13 args: `(calc_mode, n_theta, n_phi, output_format, normalization, D, A, theta0, phi0, delta_theta, delta_phi, radial_distance, gain_norm)`
3. **`get_impedance()` returns complex**: The `nec_antenna_input` object's `get_impedance()` method returns a list of Python complex numbers (one per source), not separate real/imag arrays.
4. **`get_gain()` vs `get_gain_tot()`**: `get_gain()` returns only n_theta values (one per elevation at phi=0). Use `get_gain_tot()` for the full n_theta × n_phi flat array.
5. **Radiation pattern indexing**: Each `rp_card()` call appends results at an incrementing index. The first call stores at index 0, the second at index 1, etc. The server tracks `rp_call_count` cumulatively in ServerState (only resets on model replacement) to always read the correct index.
6. **Gain array layout**: `get_gain_tot()` returns a flat numpy array indexed as `theta_idx * n_phi + phi_idx` (phi varies fastest for each theta).
7. **Building on Windows**: PyNEC requires SWIG to generate the Python wrapper (`PyNEC.py` + `PyNEC_wrap.cxx`). The pip package's sdist is incomplete — must clone from GitHub with `--recursive` and create a junction link for `necpp_src`.
8. **No native sweep mode**: The server does not use PyNEC's native linear sweep (`fr_card` with n_freq > 1) because it cannot solve non-uniform frequency lists and mislabels the final point when stop_mhz is appended as an inclusive endpoint. Instead, all frequencies are solved individually with one fr_card+rp_card pair per frequency.



## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Wire validation accepts valid and rejects invalid

*For any* wire definition, if all coordinates are finite, segments is a positive integer ≤ 2000, radius is positive and finite, and the wire has non-zero length, then validation SHALL accept it; otherwise validation SHALL reject it with a descriptive error.

**Validates: Requirements 1.2, 1.8**

### Property 2: Reference validation for sources and loads

*For any* antenna model with N wires where wire i has S_i segments, and *for any* source or load referencing wire index w and segment index s, validation SHALL accept if 0 ≤ w < N and 1 ≤ s ≤ S_w, and SHALL reject with an error identifying the invalid reference otherwise.

**Validates: Requirements 1.3, 1.4, 1.10**

### Property 3: Model creation preserves all wires

*For any* valid list of 1–2000 wire definitions, after calling `create_antenna_model`, the resulting model SHALL contain exactly that many wires with parameters matching the input.

**Validates: Requirements 1.1**

### Property 4: Real ground parameter validation

*For any* ground model of type "real", validation SHALL accept if conductivity > 0 and dielectric_constant ≥ 1.0, and SHALL reject with a descriptive error otherwise.

**Validates: Requirements 1.7, 1.11**

### Property 5: Frequency specification produces correct simulation points

*For any* valid frequency specification (single value, list of up to 1000 values, or sweep with start ≤ stop and step > 0 producing ≤ 1000 points), the simulation SHALL produce results for exactly the specified set of frequencies. For a sweep from start to stop with step s, the frequencies SHALL be {start, start+s, start+2s, ...} up to and including stop.

**Validates: Requirements 2.1, 2.2, 2.3**

### Property 6: Invalid frequencies are rejected

*For any* frequency value that is zero or negative, *for any* empty frequency list (0 entries), or *for any* sweep where start > stop, step ≤ 0, or the sweep produces > 1000 points, the server SHALL return an error response without executing the solver.

**Validates: Requirements 2.2, 2.5, 2.6, 2.7, 2.8**

### Property 7: Angular range produces correct angle combinations

*For any* valid angular range specification (azimuth 0–360°, elevation 0–180°, step ≥ 1°), the radiation pattern output SHALL contain data points within the specified range, with the total count equal to floor((az_stop - az_start)/az_step + 1) × floor((el_stop - el_start)/el_step + 1). All reported elevation values SHALL be ≤ el_stop and all reported azimuth values SHALL be ≤ az_stop.

**Validates: Requirements 3.2**

### Property 8: Maximum gain correctly identified

*For any* radiation pattern result containing at least one data point, the reported maximum gain value SHALL equal the largest gain_dbi value in the pattern array, and the reported direction SHALL match the azimuth and elevation of that point.

**Validates: Requirements 3.4**

### Property 9: Front-to-back ratio conditional inclusion

*For any* radiation pattern where the gain at the maximum-gain direction minus the gain at the direction 180° opposite in azimuth is ≥ 3 dB, the response SHALL include the front-to-back ratio equal to that difference. When the difference is < 3 dB, the front-to-back ratio SHALL be absent from the response.

**Validates: Requirements 3.5**

### Property 10: SWR calculation correctness

*For any* complex impedance Z = R + jX and *for any* positive reference impedance Z₀, the calculated SWR SHALL equal (1 + |Γ|) / (1 - |Γ|) where Γ = (Z - Z₀) / (Z + Z₀), and the result SHALL always be ≥ 1.0.

**Validates: Requirements 4.2**

### Property 11: Minimum SWR frequency correctly identified

*For any* set of impedance results across multiple frequencies, the reported minimum-SWR frequency SHALL be the frequency whose SWR value is the smallest among all simulated frequencies.

**Validates: Requirements 4.4**

### Property 12: 2:1 SWR bandwidth interpolation

*For any* set of SWR results where at least two frequencies have SWR ≤ 2.0 and the SWR exceeds 2.0 at both a lower and upper frequency within the simulated range, the response SHALL include interpolated lower and upper frequency bounds where SWR crosses 2.0, and the bandwidth SHALL satisfy lower_mhz < upper_mhz.

**Validates: Requirements 4.5**

### Property 13: Model lifecycle state machine

*For any* sequence of tool calls, after `create_antenna_model` replaces an existing model, the previous simulation results SHALL be discarded. Any subsequent call to `run_simulation`, `get_radiation_pattern`, or `get_impedance` before a new simulation has been run SHALL return an error indicating simulation must be run first (for query tools) or succeed normally (for `run_simulation` which creates new results). While no model replacement occurs, existing simulation results SHALL be preserved and remain queryable.

**Validates: Requirements 5.5, 5.6, 5.7**

### Property 14: Response envelope structure

*For any* tool call (successful or failed), the response SHALL be a JSON object containing a "success" boolean field. When success is true, the response SHALL contain a "data" field. When success is false, the response SHALL contain an "error" field with a human-readable string.

**Validates: Requirements 6.8**

### Property 15: Output schema conformance

*For any* successful radiation pattern response, every entry in the pattern array SHALL contain "azimuth_deg" (float), "elevation_deg" (float), and "gain_dbi" (float). *For any* successful impedance response, every entry SHALL contain "frequency_mhz" (float), "resistance_ohms" (float), "reactance_ohms" (float), and "swr" (float ≥ 1.0).

**Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**

## Error Handling

### Error Categories

| Category | Trigger | Response |
|----------|---------|----------|
| **Validation Error** | Invalid input parameters (bad wire geometry, out-of-range values, invalid references) | `{"success": false, "error": "<descriptive message>"}` |
| **Precondition Error** | Tool called in wrong state (no model, no simulation results) | `{"success": false, "error": "No antenna model exists. Call create_antenna_model first."}` |
| **Solver Error** | NEC2 engine internal failure | `{"success": false, "error": "NEC2 solver error: <engine message>"}` |
| **Startup Error** | PyNEC not importable | stderr message + exit(1) |

### Validation Strategy

1. **Pydantic-first**: All input validation happens via Pydantic model validators before any PyNEC calls. This catches type errors, range violations, and structural issues.
2. **Cross-field validation**: Custom validators check relationships (e.g., wire index < len(wires), start_mhz ≤ stop_mhz).
3. **Fail-fast**: First validation error stops processing and returns immediately.
4. **Descriptive messages**: Error messages identify the specific field and constraint that was violated.

### Error Propagation from PyNEC

PyNEC can raise exceptions during solver execution (e.g., singular matrix, convergence failure). These are caught at the Model Manager layer and translated into structured error responses:

```python
try:
    context.rp_card(...)
    rp = context.get_radiation_pattern(freq_index)
except Exception as e:
    return error_response(f"NEC2 solver error: {str(e)}")
```

### Convergence Warnings

NEC2 may produce warnings without failing. Since PyNEC does not expose internal warning flags, the server uses a single reliable heuristic:

1. **Negative resistance**: If `get_impedance()` returns a negative real part, this indicates the solver did not converge properly at that frequency. A warning is included in the `run_simulation` response.

Radiation pattern values of -999.99 dBi are **not** treated as convergence warnings — they represent legitimate antenna nulls where gain is theoretically -∞ (e.g., along the wire axis of a dipole). These are normal NEC2 output.

```python
{
  "success": true,
  "data": {
    ...,
    "warnings": [
      {"type": "convergence", "frequency_mhz": 145.0, "detail": "Negative resistance indicates possible convergence issue"}
    ]
  }
}
```

## Testing Strategy

### Testing Framework

- **Unit tests**: `pytest` with standard assertions
- **Property-based tests**: `hypothesis` library (Python PBT framework)
- **Mocking**: `unittest.mock` for isolating PyNEC calls during unit tests

### Property-Based Testing Configuration

Each property test runs a minimum of 100 iterations using Hypothesis. Tests are tagged with their corresponding design property:

```python
# Feature: nec2-mcp-server, Property 10: SWR calculation correctness
@given(
    resistance=st.floats(min_value=0.1, max_value=10000),
    reactance=st.floats(min_value=-10000, max_value=10000),
    z0=st.floats(min_value=0.1, max_value=1000)
)
@settings(max_examples=100)
def test_swr_calculation(resistance, reactance, z0):
    ...
```

### Test Layers

| Layer | What's Tested | Approach |
|-------|--------------|----------|
| **Validation** | Pydantic models accept/reject correctly | Property tests with Hypothesis strategies generating valid/invalid inputs |
| **SWR/Bandwidth Math** | Pure calculation functions | Property tests verifying mathematical identities (SWR ≥ 1, round-trip, monotonicity) |
| **State Machine** | Lifecycle transitions | Property tests with random sequences of tool calls |
| **Model Manager** | PyNEC API mapping | Unit tests with mocked PyNEC context |
| **Integration** | End-to-end tool calls | Example-based tests with known antenna models (dipole, monopole) |
| **Response Format** | JSON structure conformance | Property tests verifying schema on any successful response |

### Key Test Strategies

**Pure function properties (Properties 10, 11, 12):** These test mathematical calculations (SWR, min-finding, interpolation) with generated inputs. No PyNEC dependency needed.

**Validation properties (Properties 1, 2, 4, 6):** Generate random valid and invalid inputs using Hypothesis strategies. Verify accept/reject behavior matches requirements.

**State machine properties (Property 13):** Generate random sequences of tool calls (create, simulate, query, replace) and verify state transitions are correct.

**Output schema properties (Properties 14, 15):** Run tool calls with various inputs and verify all responses conform to the required JSON structure.

**Integration tests (not PBT):** Use known antenna geometries (half-wave dipole at 146 MHz, quarter-wave monopole) to verify end-to-end correctness against expected NEC2 results.

### Test File Organization

```
tests/
├── test_validation.py          # Properties 1, 2, 4, 6 (21 PBT tests)
├── test_swr_math.py            # Properties 10, 11, 12 (6 PBT tests)
├── test_radiation_pattern.py   # Properties 7, 8, 9 (3 PBT tests)
├── test_state_machine.py       # Property 13 (3 PBT tests)
├── test_response_format.py     # Properties 14, 15 (11 tests: 7 unit + 4 PBT)
├── test_frequency_spec.py      # Property 5 (4 PBT tests)
├── test_integration.py         # End-to-end with real PyNEC + Property 3 (7 tests)
├── test_models_smoke.py        # Unit tests for all Pydantic models (65 tests)
├── test_state.py               # Unit tests for ServerState (20 tests)
└── conftest.py                 # Shared fixtures, Hypothesis profiles
```

**Total: 140 tests (48 property-based + 92 unit/integration)**
