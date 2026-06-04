"""Quick script to debug beamwidth integration test failure."""
import sys
sys.path.insert(0, "src")

from nec2_mcp_server import tools
from nec2_mcp_server.state import ServerState

# Fresh state
state = ServerState()
tools.set_state(state)
tools.set_watermark_config(None)

# Create dipole
C = 299.792458e6
FREQ_MHZ = 146.0
wavelength = C / (FREQ_MHZ * 1e6)
half_len = wavelength / 4

r = tools.create_antenna_model(
    wires=[{
        "x1": 0.0, "y1": 0.0, "z1": -half_len,
        "x2": 0.0, "y2": 0.0, "z2": half_len,
        "segments": 11,
        "radius": 0.001,
    }],
    sources=[{
        "wire_index": 0, "segment_index": 6,
        "voltage_real": 1.0, "voltage_imag": 0.0,
    }],
)
print(f"create: {r['success']}")

# Simulate
r = tools.run_simulation(single_mhz=FREQ_MHZ)
print(f"simulate: {r['success']}")

# Get pattern
r = tools.get_radiation_pattern(
    elevation={"start_deg": 0.0, "stop_deg": 180.0, "step_deg": 10.0},
    azimuth={"start_deg": 0.0, "stop_deg": 350.0, "step_deg": 10.0},
)
print(f"pattern: {r['success']}")
print(f"  max_gain: {r['data']['max_gain']}")

# Try beamwidth E-plane
r = tools.get_beamwidth(frequency_mhz=FREQ_MHZ, plane="E", threshold_db=3.0)
print(f"beamwidth E: success={r['success']}")
if not r["success"]:
    print(f"  error: {r['error']}")
else:
    print(f"  data: {r['data']}")

# Try beamwidth H-plane
r = tools.get_beamwidth(frequency_mhz=FREQ_MHZ, plane="H", threshold_db=3.0)
print(f"beamwidth H: success={r['success']}")
if not r["success"]:
    print(f"  error: {r['error']}")
else:
    print(f"  data: {r['data']}")
