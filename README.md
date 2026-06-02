# NEC2 MCP Server

An MCP (Model Context Protocol) server that wraps the NEC2 electromagnetic simulation engine for wire antenna modeling. It enables LLM-based agents to create antenna models, run frequency-domain simulations, and extract radiation pattern and impedance data through structured JSON interfaces.

## Features

- **Wire antenna modeling** — Define arbitrary wire geometries with up to 2000 wires
- **Frequency-domain simulation** — Single frequency, frequency lists, or linear sweeps
- **Radiation patterns** — Far-field gain in dBi with configurable angular resolution
- **Impedance & SWR** — Complex impedance, SWR vs frequency, 2:1 bandwidth calculation
- **Ground models** — Free space, perfect ground, or real (Sommerfeld-Norton) ground
- **Save/Load models** — Serialize to native JSON (for DB/RAG) or NEC2 card deck (.nec files)
- **EZNEC compatibility** — Exported .nec files open in EZNEC Pro2+ v7.0 without errors
- **MCP integration** — Runs over stdio transport, compatible with any MCP client (Kiro, Claude Desktop, etc.)

## Tools

| Tool | Description |
|------|-------------|
| `create_antenna_model` | Define wires, sources, loads, and ground configuration |
| `run_simulation` | Execute NEC2 solver at specified frequencies, returns impedance data |
| `get_radiation_pattern` | Retrieve far-field gain pattern (dBi vs angle) |
| `get_impedance` | Retrieve impedance, SWR, min-SWR frequency, and bandwidth |
| `save_model` | Save model to native JSON or NEC2 card deck format |
| `load_model` | Load model from native JSON or NEC2 card deck format |

## Prerequisites

- Python 3.10+
- Microsoft Visual Studio with C++ Desktop Development workload (for building PyNEC)
- Git
- SWIG (installed automatically by the install script)

## Installation

Run the install script from the project root:

```bat
install.bat
```

This handles everything: cloning PyNEC source, generating SWIG wrappers, compiling the C++ extension, and installing all Python dependencies.

### Manual Installation

If you prefer manual steps:

```bash
pip install numpy swig fastmcp pydantic pytest hypothesis pytest-cov

# Clone and build PyNEC
git clone --recursive https://github.com/tmolteno/python-necpp.git _build_pynec
mklink /J "_build_pynec\PyNEC\necpp_src" "_build_pynec\necpp_src"
cd _build_pynec\PyNEC
swig -python -c++ -Inecpp_src/src -Inecpp_src -o PyNEC_wrap.cxx PyNEC.i
pip install --no-build-isolation .
cd ../..

# Install the server in editable mode
pip install -e . --no-deps
```

## Usage

### Running the Server

```bash
python -m nec2_mcp_server
```

The server communicates over stdio using the MCP JSON-RPC protocol.

### Kiro Integration

Add to your workspace `.kiro/settings/mcp.json`:

```json
{
  "mcpServers": {
    "nec2-antenna-sim": {
      "command": "python",
      "args": ["-m", "nec2_mcp_server"],
      "disabled": false,
      "autoApprove": [
        "create_antenna_model",
        "run_simulation",
        "get_radiation_pattern",
        "get_impedance",
        "save_model",
        "load_model"
      ]
    }
  }
}
```

Then ask Kiro things like:
- "Simulate a half-wave dipole at 146 MHz and show me the impedance"
- "Create a 20m band dipole 6m above average ground and sweep the SWR"
- "What's the radiation pattern of a quarter-wave vertical on 40m?"
- "Save this antenna design as a .nec file"
- "Load this NEC file and run a simulation"

### Example: 20m Band Dipole

```python
from nec2_mcp_server.tools import create_antenna_model, run_simulation, get_impedance

# Create a 10m horizontal dipole at 6m height over average ground
create_antenna_model(
    wires=[{"x1": -5, "y1": 0, "z1": 6, "x2": 5, "y2": 0, "z2": 6,
            "segments": 21, "radius": 0.001}],
    sources=[{"wire_index": 0, "segment_index": 11}],
    ground={"type": "real", "conductivity": 0.005, "dielectric_constant": 13}
)

# Sweep the 20m band
run_simulation(sweep={"start_mhz": 14.0, "stop_mhz": 14.35, "step_mhz": 0.05})

# Get SWR data
result = get_impedance(reference_impedance=50.0)
# Returns: impedance at each frequency, min SWR, 2:1 bandwidth
```

## Project Structure

```
src/nec2_mcp_server/
├── __init__.py          # Package init
├── __main__.py          # Entry point for python -m
├── server.py            # FastMCP server, tool registration, startup check
├── tools.py             # Tool handler functions (validation → delegation)
├── model_manager.py     # PyNEC API translation, simulation logic, save/load orchestration
├── models.py            # Pydantic validation models + domain dataclasses
├── state.py             # Server state management (single model lifecycle)
├── response.py          # JSON response envelope utilities
├── native_serializer.py # Native JSON format serialization/deserialization
├── nec_formatter.py     # NEC2 card deck output (Fortran-style fixed-column)
└── nec_parser.py        # NEC2 card deck parser (tolerant, batch error reporting)

tests/
├── conftest.py                  # Hypothesis profiles, antenna model fixtures
├── test_validation.py           # Property tests: wire, reference, ground, frequency validation
├── test_frequency_spec.py       # Property tests: frequency point generation
├── test_swr_math.py             # Property tests: SWR formula, min-SWR, bandwidth
├── test_radiation_pattern.py    # Property tests: angular range, max gain, F/B ratio
├── test_state_machine.py        # Property tests: model lifecycle state machine
├── test_response_format.py      # Property tests: response envelope, output schema
├── test_integration.py          # End-to-end tests with real PyNEC
├── test_models_smoke.py         # Unit tests for all Pydantic models
├── test_state.py                # Unit tests for ServerState
├── test_native_metadata_input.py # Unit tests for NativeMetadataInput validation
├── test_models_save_load.py     # Unit tests for SaveModelInput/LoadModelInput
├── test_native_serializer.py    # Unit tests for native JSON serializer
├── test_nec_formatter.py        # Unit tests for NEC card deck formatter
├── test_nec_parser.py           # Unit tests for NEC card deck parser
├── test_model_manager_save_load.py # Unit tests for save/load orchestration
├── test_save_load_integration.py   # Integration tests for save/load workflow
├── test_pbt_native_roundtrip.py    # Property: native format round-trip fidelity
├── test_pbt_nec_roundtrip.py       # Property: NEC format round-trip fidelity
├── test_pbt_schema_conformance.py  # Property: native schema conformance
├── test_pbt_metadata.py            # Property: metadata validation & auto-fill
├── test_pbt_nec_structure.py       # Property: NEC formatter structural validity
├── test_pbt_parser_tolerance.py    # Property: parser tolerates format variations
├── test_pbt_error_collection.py    # Property: parser collects all errors
├── test_pbt_state_preservation.py  # Property: load failure preserves state
└── test_pbt_context_rebuild.py     # Property: load native rebuilds context
```

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run only unit tests (no PyNEC required)
python -m pytest tests/ -v --ignore=tests/test_integration.py

# Run with coverage
python -m pytest tests/ --cov=nec2_mcp_server --cov-report=term-missing

# Use Hypothesis CI profile (200 examples per property)
python -m pytest tests/ --hypothesis-profile=ci
```

**Test suite: 315 tests** (57 property-based + 258 unit/integration), covering all 24 correctness properties from the design specifications.

## Response Format

All tool responses use a consistent JSON envelope:

```json
{"success": true, "data": { ... }}
{"success": false, "error": "Human-readable error message"}
```

### Units

| Quantity | Unit | Field name |
|----------|------|-----------|
| Gain | dBi | `gain_dbi` |
| Angles | degrees | `azimuth_deg`, `elevation_deg` |
| Impedance | ohms | `resistance_ohms`, `reactance_ohms` |
| Frequency | MHz | `frequency_mhz` |
| SWR | dimensionless (≥ 1.0) | `swr` |

## Technical Details

- **Simulation engine**: NEC2 method-of-moments via PyNEC (C++ nec2++ bindings)
- **MCP framework**: FastMCP with decorator-based tool registration
- **Validation**: Pydantic v2 with field validators and model validators
- **Testing**: Hypothesis property-based testing + pytest
- **Transport**: stdio (JSON-RPC over stdin/stdout)
- **State model**: Single antenna model in memory, replaced on each `create_antenna_model` or `load_model` call

## License

GPLv2 (inherited from PyNEC/nec2++)
