# Design Document: NEC File Load/Save

## Overview

This feature adds two MCP tools (`save_model` and `load_model`) to the NEC2 MCP server, enabling serialization and deserialization of antenna models in two formats:

1. **Native JSON** — a structured, versioned format for database storage and RAG processing by the consuming application
2. **NEC card deck** — the standard NEC2 text format for interoperability with external tools (EZNEC, 4nec2, xnec2c, cocoaNEC)

The server produces serialized content on explicit request only and does not persist anything to disk. The consuming application is responsible for storage.

### Design Decisions

- **No file I/O**: The tools accept/return string content, not file paths. This keeps the server stateless with respect to the filesystem.
- **Separate formatter/parser modules**: NEC format handling is complex enough to warrant dedicated `nec_formatter.py` and `nec_parser.py` modules rather than embedding logic in `model_manager.py`.
- **Native format uses Python's `json` module**: Ensures full double-precision fidelity without lossy formatting.
- **Batch error reporting for NEC import**: The parser collects all validation errors before returning, giving the user a complete picture of issues rather than failing on the first error.
- **Store model input on state**: `create_antenna_model` must store the validated `CreateAntennaModelInput` on `ServerState` so that `save_model` can serialize it. This is a prerequisite modification to the existing tool.
- **SWR computed at save time**: The native format includes SWR computed against a 50Ω reference impedance at serialization time, since `ImpedancePoint` does not store SWR. SWR is capped at 999.99 to ensure strict JSON compliance (no Infinity tokens).
- **Strict JSON output**: `serialize_native` uses `json.dumps(allow_nan=False)` to guarantee RFC 8259 compliance. This prevents non-standard tokens like `Infinity` or `NaN` from appearing in the output.
- **Metadata validated at load time**: `deserialize_native` validates metadata against `NativeMetadataInput` at parse time, preventing invalid metadata from being stored in state and causing deferred failures on re-save.
- **Simulation data schema-validated at load time**: `deserialize_native` validates all simulation fields (type checks, finiteness, required keys) before constructing dataclasses, preventing raw `KeyError` or type contamination from malformed documents.
- **Formatter accepts model data, not state**: The `nec_formatter` and `native_serializer` accept model input data directly (not the `ServerState` object) for better testability and separation of concerns.
- **Load rebuilds PyNEC context**: `load_model` rebuilds the PyNEC simulation context using the same logic as `create_antenna_model`, enabling subsequent `run_simulation` calls.
- **Metadata auto-fill from state**: When `load_model` native is called, metadata is stored in state. Subsequent `save_model` native calls can omit metadata and the stored values are used.

## Architecture

```mermaid
graph TD
    subgraph MCP Layer
        S[server.py] --> T[tools.py]
    end

    subgraph Business Logic
        T --> MM[model_manager.py]
        MM --> NF[nec_formatter.py]
        MM --> NP[nec_parser.py]
        MM --> NS[native_serializer.py]
    end

    subgraph State
        MM --> ST[state.py]
    end

    subgraph Models
        T --> M[models.py]
        NP --> M
        NS --> M
    end
```

The architecture follows the existing pattern:
1. `server.py` registers MCP tools with FastMCP, delegating to `tools.py`
2. `tools.py` validates input with Pydantic models and delegates to `model_manager.py`
3. `model_manager.py` orchestrates save/load operations, delegating format-specific work to new modules
4. New modules handle serialization/deserialization:
   - `native_serializer.py` — JSON serialization/deserialization for the native format
   - `nec_formatter.py` — model-to-NEC card deck conversion
   - `nec_parser.py` — NEC card deck-to-model parsing

## Components and Interfaces

### New Modules

#### `native_serializer.py`

Responsible for converting between the server's internal model data and the native JSON format.

```python
def serialize_native(
    model_input: CreateAntennaModelInput,
    metadata: NativeMetadataInput,
    simulation_results: Optional[SimulationResults],
) -> str:
    """Serialize model + simulation results to native JSON string.
    
    SWR is computed against 50Ω reference for each impedance point,
    capped at 999.99 to avoid non-standard JSON (Infinity).
    Radiation patterns are serialized keyed by frequency (MHz).
    All numeric values use full double-precision via json module.
    Output is produced with allow_nan=False for strict JSON compliance.
    """

def deserialize_native(content: str) -> NativeDocument:
    """Parse and validate native JSON content. Returns structured document.
    
    Raises NativeFormatError with specific message on:
    - Malformed JSON (parsing error, no further validation attempted)
    - Unsupported schema_version
    - Invalid metadata (name/description/tags validation)
    - Invalid model data (same rules as create_antenna_model)
    - Invalid simulation data (missing fields, non-finite numbers, type errors)
    """
```

#### `nec_formatter.py`

Responsible for producing NEC2 Fortran-style fixed-column card decks.

```python
def format_nec_deck(
    model_input: CreateAntennaModelInput,
    simulation_results: Optional[SimulationResults] = None,
    comments: list[str] | None = None,
) -> str:
    """Format the antenna model as a NEC2 card deck string.
    
    Produces cards in order: CM/CE, GW, GE, GN, LD, EX, FR, RP, EN.
    Uses scientific notation with 5 decimal places in fixed 12-character fields.
    GW cards: 96 chars (2 + 2×5 int + 7×12 float).
    Other cards: ≤80 chars (2 + 4×5 int + up to 6×12 float, typically fewer fields).
    RP card is always emitted with default parameters (0-180° elev, 0-360° azimuth, 5° steps)
    so EZNEC can compute/display radiation patterns on import.
    """
```

#### `nec_parser.py`

Responsible for parsing NEC2 card deck text into validated model components.

```python
def parse_nec_deck(content: str) -> ParsedNecModel:
    """Parse NEC2 card deck text into model components.
    
    Two-pass approach:
    1. Parse all cards, collecting structural errors
    2. Validate cross-references (tag existence, segment bounds)
    
    Raises NecParseError with ALL collected validation errors on failure.
    Tolerates: mixed delimiters, case variations, whitespace, blank lines.
    Ignores: EN, FR, RP cards.
    """
```

### Modified Modules

#### `models.py` — New Pydantic Models

```python
class NativeMetadataInput(BaseModel):
    """Metadata for native format save operations."""
    name: str          # 1-200 characters
    description: str   # 1-2000 characters
    tags: list[str]    # 1-20 items, each 1-50 characters

class SaveModelInput(BaseModel):
    """Input validation for save_model tool."""
    format: Literal["native", "nec"]
    metadata: Optional[NativeMetadataInput] = None  # required when format="native" and no state metadata
    comments: Optional[list[str]] = None            # used when format="nec", max 20, each max 76 chars

class LoadModelInput(BaseModel):
    """Input validation for load_model tool."""
    format: Literal["native", "nec"]
    content: str  # max 5,000,000 for native, 1,000,000 for nec
```

#### `state.py` — Extended State

```python
@dataclass
class ServerState:
    # ... existing fields ...
    
    native_metadata: Optional[dict] = field(default=None)
    """Stored metadata from the last native format load or save (name, description, tags).
    Used as fallback when save_model is called without explicit metadata."""

    model_input: Optional[CreateAntennaModelInput] = field(default=None)
    """The validated model input, stored for serialization by save_model.
    Set by create_antenna_model and load_model."""
    
    comments: Optional[list[str]] = field(default=None)
    """Comment text from NEC import or native load, preserved for round-trip."""
```

**Prerequisite modification to `model_manager.create_model()`:** Must store the validated `CreateAntennaModelInput` on `state.model_input` alongside the existing `context` and `model_metadata` storage. This ensures `save_model` can serialize the current model without reconstructing it from the PyNEC context.

#### `tools.py` — New Handlers

```python
def save_model(**kwargs) -> dict:
    """Handle save_model tool call.
    
    1. Check model exists
    2. Validate SaveModelInput
    3. Resolve metadata (explicit param > stored state > error)
    4. Delegate to model_manager.save_model()
    """

def load_model(**kwargs) -> dict:
    """Handle load_model tool call.
    
    1. Validate LoadModelInput
    2. Delegate to model_manager.load_model()
    3. On success: state is replaced atomically
    4. On failure: state preserved unchanged
    """
```

#### `server.py` — New Tool Registrations

```python
@mcp.tool()
def save_model(
    format: str,
    metadata: Optional[dict] = None,
    comments: Optional[list[str]] = None,
) -> dict:
    """Save the current antenna model in the specified format."""

@mcp.tool()
def load_model(format: str, content: str) -> dict:
    """Load an antenna model from the specified format."""
```

### Interface Contracts

#### Save Model Flow

```mermaid
sequenceDiagram
    participant Client
    participant Server as server.py
    participant Tools as tools.py
    participant MM as model_manager.py
    participant NS as native_serializer.py
    participant NF as nec_formatter.py

    Client->>Server: save_model(format, metadata?, comments?)
    Server->>Tools: save_model(**kwargs)
    Tools->>Tools: Validate SaveModelInput
    Tools->>Tools: Check state.has_model()
    Tools->>MM: save_model(validated_input, state)
    alt format="native"
        MM->>MM: Resolve metadata (param or state.native_metadata)
        MM->>NS: serialize_native(model_input, metadata, simulation_results)
        NS-->>MM: JSON string
    else format="nec"
        MM->>NF: format_nec_deck(model_input, simulation_results, comments)
        NF-->>MM: NEC card deck string
    end
    MM-->>Tools: success_response({content: ...})
    Tools-->>Server: response dict
    Server-->>Client: response envelope
```

#### Load Model Flow

```mermaid
sequenceDiagram
    participant Client
    participant Server as server.py
    participant Tools as tools.py
    participant MM as model_manager.py
    participant NS as native_serializer.py
    participant NP as nec_parser.py

    Client->>Server: load_model(format, content)
    Server->>Tools: load_model(**kwargs)
    Tools->>Tools: Validate LoadModelInput
    Tools->>MM: load_model(validated_input, state)
    alt format="native"
        MM->>NS: deserialize_native(content)
        NS-->>MM: NativeDocument
        MM->>MM: Validate model via CreateAntennaModelInput
        MM->>MM: Rebuild PyNEC context (same as create_antenna_model)
        MM->>MM: Restore simulation results if present
        MM->>MM: Store metadata in state
    else format="nec"
        MM->>NP: parse_nec_deck(content)
        NP-->>MM: ParsedNecModel
        MM->>MM: Build CreateAntennaModelInput from parsed data
        MM->>MM: Build PyNEC context (same as create_antenna_model)
        MM->>MM: Clear simulation results
    end
    MM->>MM: Atomically replace state (only on full success)
    MM-->>Tools: success_response({metadata...})
    Tools-->>Server: response dict
    Server-->>Client: response envelope
```

## Data Models

### Native JSON Format Schema (v1.0)

```json
{
  "schema_version": "1.0",
  "metadata": {
    "name": "Half-Wave Dipole 146 MHz",
    "description": "Simple dipole for 2m band, 10m height over average ground",
    "tags": ["dipole", "vhf", "2m", "146mhz"]
  },
  "model": {
    "wires": [
      {
        "x1": -0.49, "y1": 0.0, "z1": 10.0,
        "x2": 0.49, "y2": 0.0, "z2": 10.0,
        "segments": 21,
        "radius": 0.001
      }
    ],
    "sources": [
      {
        "wire_index": 0,
        "segment_index": 11,
        "voltage_real": 1.0,
        "voltage_imag": 0.0
      }
    ],
    "loads": null,
    "ground": {
      "type": "real",
      "conductivity": 0.005,
      "dielectric_constant": 13.0
    }
  },
  "simulation": {
    "frequencies_mhz": [144.0, 145.0, 146.0, 147.0, 148.0],
    "impedance": [
      {
        "frequency_mhz": 146.0,
        "resistance_ohms": 72.5,
        "reactance_ohms": -1.2,
        "swr": 1.45
      }
    ],
    "radiation_patterns": {
      "146.0": {
        "points": [
          {"azimuth_deg": 0.0, "elevation_deg": 90.0, "gain_dbi": 2.15}
        ],
        "max_gain_dbi": 7.8,
        "max_gain_azimuth_deg": 0.0,
        "max_gain_elevation_deg": 25.0,
        "front_to_back_ratio_db": null
      }
    }
  }
}
```

**Key decisions reflected:**
- `simulation.impedance[].swr` is computed at save time against 50Ω reference
- `simulation.radiation_patterns` is keyed by frequency (MHz as string key) to preserve the per-frequency structure from `SimulationResults.radiation_patterns: Dict[float, RadiationPatternData]`
- All numeric values are serialized via Python's `json` module with full double-precision

### Internal Data Structures

#### `ParsedNecModel` (returned by parser)

```python
@dataclass
class ParsedNecModel:
    """Result of parsing a NEC2 card deck."""
    wires: list[WireDefinition]
    sources: list[ExcitationSource]
    loads: list[LoadingElement]         # empty list if none
    ground: Optional[GroundModel]
    comments: list[str]                 # empty list if none
```

#### `NativeDocument` (returned by deserializer)

```python
@dataclass
class NativeDocument:
    """Validated native JSON document."""
    schema_version: str
    metadata: dict                       # {name, description, tags}
    model_input: CreateAntennaModelInput # validated model
    simulation: Optional[SimulationResults]
```

#### `NecParseError` (raised by parser on failure)

```python
class NecParseError(Exception):
    """Raised when NEC card deck parsing fails."""
    errors: list[str]  # All collected validation errors
```

#### `NativeFormatError` (raised by deserializer on failure)

```python
class NativeFormatError(Exception):
    """Raised when native format parsing/validation fails."""
    message: str
    is_json_error: bool  # True if the JSON itself couldn't be parsed
```

### NEC2 Card Format Reference

The NEC2 uses fixed-column format with fields separated by spaces. Each card type has a specific field layout. Float fields use scientific notation with 5 decimal places in 12-character fields (right-justified). Integer fields use 5-character right-justified format:

#### GW Card (Wire Specification) — 96 characters
```
Cols  1- 2: Card type "GW"
Cols  3- 7: Tag number (I5, right-justified integer)
Cols  8-12: Number of segments (I5, right-justified integer)
Cols 13-24: X1 coordinate (E12.5, scientific notation)
Cols 25-36: Y1 coordinate (E12.5)
Cols 37-48: Z1 coordinate (E12.5)
Cols 49-60: X2 coordinate (E12.5)
Cols 61-72: Y2 coordinate (E12.5)
Cols 73-84: Z2 coordinate (E12.5)
Cols 85-96: Wire radius (E12.5)
```
Total: 2 + 5 + 5 + 7×12 = 96 characters. This format is accepted by all NEC2 implementations including EZNEC Pro2+ which uses free-format parsing.

#### EX Card (Excitation) — 46 characters
```
Cols  1- 2: Card type "EX"
Cols  3- 7: Excitation type (I5, always 0 for voltage source)
Cols  8-12: Wire tag number (I5)
Cols 13-17: Segment index (I5)
Cols 18-22: Reserved (I5, always 0)
Cols 23-34: Voltage real (E12.5)
Cols 35-46: Voltage imaginary (E12.5)
```

#### GE Card (Geometry End) — 7 characters minimum
```
Cols  1- 2: Card type "GE"
Cols  3- 7: Ground flag (I5: 0=free space, 1=ground present)
```

#### GN Card (Ground) — 46 characters for real ground
```
Cols  1- 2: Card type "GN"
Cols  3- 7: Ground type (I5: 0=free space, 1=perfect, 2=real)
Cols  8-12: Number of radials (I5, 0)
Cols 13-17: Reserved (I5, 0)
Cols 18-22: Reserved (I5, 0)
Cols 23-34: Dielectric constant (E12.5)
Cols 35-46: Conductivity (E12.5)
```

#### LD Card (Loading) — 58 characters
```
Cols  1- 2: Card type "LD"
Cols  3- 7: Load type (I5, 4=RLC series)
Cols  8-12: Wire tag (I5)
Cols 13-17: Segment start (I5)
Cols 18-22: Segment end (I5, same as start for single segment)
Cols 23-34: Resistance (E12.5)
Cols 35-46: Inductance (E12.5)
Cols 47-58: Capacitance (E12.5)
```

#### FR Card (Frequency) — 46 characters
```
Cols  1- 2: Card type "FR"
Cols  3- 7: Type (I5, 0=linear)
Cols  8-12: Number of steps (I5)
Cols 13-17: Reserved (I5, 0)
Cols 18-22: Reserved (I5, 0)
Cols 23-34: Start frequency MHz (E12.5)
Cols 35-46: Step increment MHz (E12.5)
```

#### RP Card (Radiation Pattern) — 70 characters
```
Cols  1- 2: Card type "RP"
Cols  3- 7: Mode (I5, 0=normal)
Cols  8-12: Theta steps (I5, 37 for 0-180° in 5° steps)
Cols 13-17: Phi steps (I5, 73 for 0-360° in 5° steps)
Cols 18-22: Output format (I5, 1000=power gain)
Cols 23-34: Theta start (E12.5, 0.0)
Cols 35-46: Phi start (E12.5, 0.0)
Cols 47-58: Theta step (E12.5, 5.0)
Cols 59-70: Phi step (E12.5, 5.0)
```

#### EN Card (End) — 2 characters minimum
```
Cols  1- 2: Card type "EN"
```

## Prerequisite Modification

### `model_manager.create_model()` — Store Model Input

The existing `create_model()` function must be modified to store the validated `CreateAntennaModelInput` on `state.model_input`:

```python
def create_model(validated_input: CreateAntennaModelInput, state: ServerState) -> dict:
    # ... existing PyNEC context building logic ...
    
    # NEW: Store the validated input for save_model serialization
    state.model_input = validated_input
    
    # ... existing metadata storage and response ...
```

This is essential because `save_model` needs the original wire definitions, sources, loads, and ground configuration to serialize. The PyNEC context is opaque and cannot be reverse-engineered back to model parameters.

## Correctness Properties

### Property 1: Native Format Round-Trip Fidelity

*For any* valid `CreateAntennaModelInput` (with arbitrary wire coordinates, segment counts, radii, sources, loads, and ground configuration) and any valid simulation results, serializing to native JSON format and then deserializing back SHALL produce a model with identical wire definitions, excitation sources, loads, ground configuration, and simulation data — all numeric values preserved with exact double-precision equality.

**Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5, 1.9**

### Property 2: NEC Format Round-Trip Fidelity

*For any* valid `CreateAntennaModelInput`, serializing to NEC card deck format and then parsing back SHALL produce an equivalent model: wire coordinates within 1e-6 meters, segment counts exactly equal, radii within 1e-9 meters, excitation source wire indices and segment indices exactly equal, voltage values within 1e-6, load parameter values within 1e-9, and ground type/parameters within 1e-9.

**Validates: Requirements 6.6, 6.7, 6.8, 6.9**

### Property 3: Native Serialization Schema Conformance

*For any* valid `CreateAntennaModelInput` and valid metadata (name, description, tags), serializing to native format SHALL produce a JSON document containing: a `schema_version` string field, a `metadata` object with name/description/tags, a `model` object with wires/sources/loads/ground arrays matching the input, and a `simulation` field that is either null (when no results exist) or an object with frequencies/impedance/radiation_patterns (when results exist).

**Validates: Requirements 1.1, 1.2, 1.4, 1.5, 1.6**

### Property 4: Metadata Validation and Auto-Fill

*For any* metadata input where `name` is empty or exceeds 200 characters, or `description` is empty or exceeds 2000 characters, or `tags` has 0 or more than 20 items, or any tag is empty or exceeds 50 characters, the `save_model` tool SHALL return an error response identifying the invalid field. *For any* state with stored metadata from a previous load, calling `save_model` without explicit metadata SHALL use the stored metadata successfully.

**Validates: Requirements 1.3, 1.8, 2.6, 8.8**

### Property 5: NEC Formatter Structural Validity

*For any* valid `CreateAntennaModelInput`, the NEC formatter SHALL produce output where: cards appear in standard order (CM/CE before GW before GE before GN before LD before EX before FR before RP before EN), all floating-point values use scientific notation with at least 5 decimal places (4 for negative values in 12-char fields), integer fields contain no decimal points, GW card lines are exactly 96 characters (2 + 2×5 int + 7×12 float), all other card lines do not exceed 80 characters, and an RP card is always present with default parameters.

**Validates: Requirements 5.1, 5.2, 5.3, 5.4, 7.1, 7.2, 7.3, 7.4, 7.6, 7.7, 7.8**

### Property 6: NEC Parser Tolerates Format Variations

*For any* valid NEC card deck, the parser SHALL successfully parse the model regardless of: delimiter choice (commas, spaces, tabs, or mixed), card type case (uppercase, lowercase, mixed), leading/trailing whitespace on lines, blank lines interspersed between cards, and presence of EN/FR/RP cards (which are ignored).

**Validates: Requirements 5.5, 5.7, 5.8, 5.9, 7.9, 7.10**

### Property 7: NEC Parser Collects All Validation Errors

*For any* NEC card deck containing multiple invalid cards (GW cards with zero-length wires or invalid segments, EX cards referencing non-existent tags, LD cards with non-finite values), the parser SHALL report ALL validation errors in a single error response rather than stopping at the first error encountered.

**Validates: Requirements 4.8, 4.9, 4.10, 4.11**

### Property 8: Load Failure Preserves Existing State

*For any* existing server state (with a loaded model and optional simulation results), when `load_model` is called with invalid content (malformed JSON, invalid schema, or invalid NEC card deck), the server SHALL preserve the existing model, simulation results, and metadata unchanged after the failed operation.

**Validates: Requirements 2.7, 2.8, 8.6**

### Property 9: Load Native Rebuilds Simulation Context

*For any* valid native document loaded via `load_model`, the server SHALL be in a state where `run_simulation` can be called successfully (PyNEC context is rebuilt). If the loaded document contains simulation results, `get_impedance` and `get_radiation_pattern` SHALL also be immediately callable without re-running the simulation.

**Validates: Requirements 2.1, 2.4**

## Error Handling

### Error Categories

| Category | Trigger | Response |
|----------|---------|----------|
| No model | `save_model` called with no model loaded | `error_response("No antenna model exists")` |
| No metadata | `save_model` native, no param and no state metadata | `error_response("Metadata required: no metadata provided and none stored in state")` |
| Invalid metadata | `save_model` native with bad metadata values | `error_response("Invalid metadata: {field} {reason}")` |
| Malformed JSON | `load_model` native with unparseable JSON | `error_response("JSON parsing error: {detail}")` |
| Schema version | `load_model` native with unknown schema_version | `error_response("Unsupported schema version: {version}")` |
| Model validation | `load_model` native with invalid model data | `error_response("Model validation error: {detail}")` |
| Empty NEC input | `load_model` nec with no geometry | `error_response("No valid antenna geometry found")` |
| Invalid NEC cards | `load_model` nec with bad card values | `error_response("NEC parsing errors: {list of errors}")` |
| Missing excitation | `load_model` nec with no EX cards | `error_response("At least one excitation source is required")` |
| Content too large | `load_model` with content exceeding size limit | `error_response("Content exceeds maximum size")` |

### State Preservation on Error

All error conditions in `load_model` follow the same pattern:
1. Attempt parsing/validation on the input in isolation
2. If any step fails, return error response immediately
3. Only modify server state after ALL validation passes AND PyNEC context is successfully built
4. This ensures atomic behavior — either the entire load succeeds or state is unchanged

### Error Accumulation in NEC Parser

The NEC parser uses a two-pass approach:
1. **First pass**: Parse all cards line-by-line, collecting structural errors (bad field counts, non-numeric values, non-finite values)
2. **Validation pass**: After parsing all cards, validate cross-references (tag existence for EX/LD cards, segment bounds)
3. **Report**: If any errors accumulated, raise `NecParseError` with all errors

## Testing Strategy

### Property-Based Testing

This feature is well-suited to property-based testing because:
- The serialization/deserialization logic is pure (no I/O, no external services)
- The input space is large (arbitrary wire coordinates, counts, voltage values)
- Round-trip properties are the gold standard for testing serializers/parsers
- Parser robustness (delimiter/case/whitespace tolerance) benefits from random variation

**Library**: [Hypothesis](https://hypothesis.readthedocs.io/) (Python PBT framework, already present in the project)

**Configuration**: Minimum 100 iterations per property test.

**Tag format**: Each test tagged with `# Feature: nec-file-load-save, Property {N}: {title}`

### Property Tests (9 properties)

| Property | What it tests | Key generators |
|----------|--------------|----------------|
| 1. Native round-trip | Serialize → deserialize preserves everything | Random `CreateAntennaModelInput` + `SimulationResults` |
| 2. NEC round-trip | Format → parse preserves within tolerance | Random `CreateAntennaModelInput` |
| 3. Schema conformance | Output structure matches spec | Random valid models + metadata |
| 4. Metadata validation + auto-fill | Rejects invalid, uses stored | Random invalid metadata + state with metadata |
| 5. Formatter structure | Card order, format, line length | Random valid models |
| 6. Parser tolerance | Delimiter/case/whitespace flexibility | Random valid decks with format variations |
| 7. Error collection | All errors reported together | Random invalid card decks |
| 8. State preservation | Failed loads don't modify state | Random invalid content + pre-existing state |
| 9. Context rebuild | Load native enables run_simulation | Random valid native documents |

### Unit Tests (Example-Based)

- `save_model` with no model loaded returns error
- `save_model` native without metadata (and no state metadata) returns error
- `save_model` native without explicit metadata but with state metadata succeeds (auto-fill)
- `save_model` native with explicit metadata overrides stored state metadata
- `load_model` native with unsupported schema_version returns error
- `load_model` native with malformed JSON returns JSON error (not validation error)
- `load_model` nec with empty input returns error
- `load_model` nec with geometry but no EX cards returns error
- NEC format with comments produces CM/CE cards
- NEC format without comments omits CM/CE cards
- `load_model` nec clears previous simulation results
- `load_model` native with simulation:null clears results
- `load_model` native with simulation results makes get_impedance callable
- `load_model` native preserves metadata for subsequent saves
- `create_antenna_model` stores model_input on state
- Response envelope structure matches spec
- SWR in native format computed correctly (50Ω reference)
- Radiation patterns in native format keyed by frequency string

### Integration Tests

- EZNEC compatibility: Generate .nec file from known antenna model, verify manually in EZNEC Pro2+ v7.0
- End-to-end tool registration: Verify `save_model` and `load_model` are registered and callable via FastMCP
- Full workflow: create → simulate → save native → load native → get_impedance returns same data

### Test Generators (Hypothesis Strategies)

Key custom strategies needed:

```python
@st.composite
def valid_wire(draw):
    """Generate a random valid WireDefinition."""

@st.composite
def valid_model_input(draw):
    """Generate a random valid CreateAntennaModelInput."""

@st.composite
def valid_simulation_results(draw, model_input):
    """Generate random valid SimulationResults consistent with model."""

@st.composite
def valid_native_metadata(draw):
    """Generate valid name/description/tags."""

@st.composite
def invalid_native_metadata(draw):
    """Generate metadata that fails validation."""

@st.composite
def valid_nec_deck(draw):
    """Generate a valid NEC card deck string from random model."""

@st.composite  
def nec_deck_with_format_variations(draw):
    """Generate valid NEC deck with random delimiters, casing, whitespace."""

@st.composite
def invalid_nec_deck(draw):
    """Generate NEC deck with multiple validation errors."""
```
