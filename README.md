# NEC2 MCP Server

An MCP (Model Context Protocol) server that wraps the NEC2 electromagnetic simulation engine for wire antenna modeling. It enables LLM-based agents to create antenna models, run frequency-domain simulations, extract radiation pattern and impedance data, generate plots, and optimize designs through structured JSON interfaces.

## Features

- **Wire antenna modeling** — Define arbitrary wire geometries with up to 2000 wires
- **Frequency-domain simulation** — Single frequency, frequency lists, or linear sweeps
- **Radiation patterns** — Far-field gain in dBi with configurable angular resolution
- **Impedance & SWR** — Complex impedance, SWR vs frequency, 2:1 bandwidth calculation
- **Beamwidth analysis** — -3 dB (or configurable) beamwidth in E-plane, H-plane, or both
- **Impedance plotting** — SWR vs frequency, Smith chart, impedance vs frequency (SVG/PNG)
- **Radiation pattern plotting** — 2D polar/rectangular (SVG/PNG) and interactive 3D surface (HTML)
- **Geometry visualization** — Interactive 3D view of antenna wire structure, feed points, and ground plane (HTML)
- **Single-parameter optimization** — Golden section search for min SWR, max gain, or target impedance
- **Ground models** — Free space, perfect ground, or real (Sommerfeld-Norton) ground
- **Save/Load models** — Serialize to native JSON (for DB/RAG) or NEC2 card deck (.nec files)
- **EZNEC compatibility** — Exported .nec files open in EZNEC Pro2+ v7.0 without errors
- **Watermark support** — Optional server-level text or image watermarks on all plot outputs
- **MCP integration** — Runs over stdio transport, compatible with any MCP client (Kiro, Claude Desktop, etc.)

## Tools

| Tool | Description |
|------|-------------|
| `create_antenna_model` | Define wires, sources, loads, and ground configuration |
| `run_simulation` | Execute NEC2 solver at specified frequencies |
| `get_radiation_pattern` | Retrieve far-field gain pattern (dBi vs angle) |
| `get_impedance` | Retrieve impedance, SWR, min-SWR frequency, and bandwidth |
| `save_model` | Save model to native JSON or NEC2 card deck format |
| `load_model` | Load model from native JSON or NEC2 card deck format |
| `get_beamwidth` | Compute beamwidth in E-plane, H-plane, or both |
| `plot_impedance` | Generate SWR, Smith chart, or Z vs freq plots (SVG/PNG) |
| `plot_radiation_pattern` | Generate polar, rectangular, or 3D surface plots |
| `plot_geometry` | Visualize antenna wire structure in interactive 3D |
| `optimize_antenna` | Optimize one parameter for min SWR, max gain, or target Z |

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
pip install numpy swig fastmcp pydantic matplotlib plotly pytest hypothesis pytest-cov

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
        "load_model",
        "get_beamwidth",
        "plot_impedance",
        "plot_radiation_pattern",
        "plot_geometry",
        "optimize_antenna"
      ]
    }
  }
}
```

Then ask Kiro things like:
- "Simulate a half-wave dipole at 146 MHz and show me the impedance"
- "Create a 20m band dipole 6m above average ground and sweep the SWR"
- "What's the radiation pattern of a quarter-wave vertical on 40m?"
- "Plot the SWR curve for this antenna across the band"
- "Show me a 3D radiation pattern"
- "Optimize dipole length for minimum SWR at 14.175 MHz"
- "Save this antenna design as a .nec file"

### Optional: Watermark Configuration

Set environment variables before starting the server to add watermarks to all plot outputs:

```bash
set NEC2_WATERMARK_TEXT=AntennaLab.app
set NEC2_WATERMARK_OPACITY=0.15
set NEC2_WATERMARK_POSITION=bottom_right
```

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

## Python Library API

The server also exposes a direct Python API via the `Simulator` class, for embedding NEC2 simulation in Python applications without MCP transport:

```python
from nec2_mcp_server import Simulator, ValidationError, ModelError, SimulationError

sim = Simulator()

# Create a half-wave dipole
sim.create_model(
    wires=[{"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5,
            "segments": 11, "radius": 0.001}],
    sources=[{"wire_index": 0, "segment_index": 6}],
)

# Run simulation
result = sim.run_simulation(frequency_mhz=300.0)
print(f"Impedance: {result.impedance[0].resistance_ohms:.1f} + "
      f"j{result.impedance[0].reactance_ohms:.1f} Ω")

# Get SWR with custom reference
impedance = sim.get_impedance(reference_impedance=50.0)
print(f"SWR: {impedance.min_swr:.2f}")

# Generate plots (returns bytes for 2D, str for 3D HTML)
sim.run_simulation(sweep={"start_mhz": 280, "stop_mhz": 320, "step_mhz": 2})
swr_plot = sim.plot_impedance("swr_vs_freq", format="png")

# Save/load models
nec_content = sim.save_model("nec")
json_content = sim.save_model("native", metadata={"name": "My Dipole",
                                                   "description": "Test",
                                                   "tags": ["dipole"]})
```

Each `Simulator` instance owns isolated state — multiple instances can coexist without interference. The exception hierarchy (`ValidationError`, `ModelError`, `SimulationError`) inherits from `NEC2Error`.

The package includes a `py.typed` marker for PEP 561 type checking support.

## Project Structure

```
src/nec2_mcp_server/
├── __init__.py          # Package init
├── __main__.py          # Entry point for python -m
├── server.py            # FastMCP server, tool registration, startup/watermark config
├── tools.py             # Tool handler functions (validation → delegation)
├── model_manager.py     # PyNEC API translation, simulation logic, save/load orchestration
├── models.py            # Pydantic validation models + domain dataclasses
├── state.py             # Server state management (single model lifecycle)
├── response.py          # JSON response envelope utilities
├── native_serializer.py # Native JSON format serialization/deserialization
├── nec_formatter.py     # NEC2 card deck output (Fortran-style fixed-column)
├── nec_parser.py        # NEC2 card deck parser (tolerant, batch error reporting)
├── beamwidth.py         # Beamwidth computation from pattern data
├── optimizer.py         # Golden section search single-parameter optimizer
└── renderers/
    ├── __init__.py              # PlotRenderer protocol, factory, registry
    ├── protocol.py              # PlotRenderer protocol definition
    ├── matplotlib_renderer.py   # 2D plots: SWR, Smith chart, Z vs freq, polar, rectangular
    ├── plotly_renderer.py       # 3D plots: radiation pattern surface + geometry visualization
    └── watermark.py             # WatermarkConfig model and application logic
```

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run only unit tests (no PyNEC required)
python -m pytest tests/ -v --ignore=tests/test_integration.py --ignore=tests/test_integration_phase2.py

# Run with coverage
python -m pytest tests/ --cov=nec2_mcp_server --cov-report=term-missing

# Use Hypothesis CI profile (200 examples per property)
python -m pytest tests/ --hypothesis-profile=ci
```

**Test suite: 658 tests** covering all correctness properties from the design specifications across Phases 1 and 2.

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
| Beamwidth | degrees | `beamwidth_deg` |

## Technical Details

- **Simulation engine**: NEC2 method-of-moments via PyNEC (C++ nec2++ bindings)
- **MCP framework**: FastMCP with decorator-based tool registration
- **Validation**: Pydantic v2 with field validators and model validators
- **2D plotting**: matplotlib ≥ 3.7 (SVG/PNG output)
- **3D plotting**: Plotly ≥ 5.15 (self-contained HTML output)
- **Optimization**: Golden section search (no scipy dependency)
- **Testing**: Hypothesis property-based testing + pytest
- **Transport**: stdio (JSON-RPC over stdin/stdout)
- **State model**: Single antenna model in memory, replaced on each `create_antenna_model` or `load_model` call

## License

GPLv2 (inherited from PyNEC/nec2++)
