"""Integration tests for the NEC2 MCP Server using real PyNEC.

These tests exercise the full tool handler pipeline with a real NEC2 solver.
They are skipped if PyNEC is not installed.

Task 9.2: End-to-end integration tests
Task 9.3: Property 3 - Model creation preserves all wires
"""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from nec2_mcp_server import tools
from nec2_mcp_server.state import ServerState

# Check PyNEC availability
try:
    import PyNEC

    PYNEC_AVAILABLE = True
except ImportError:
    PYNEC_AVAILABLE = False


# =============================================================================
# Helpers
# =============================================================================


def _fresh_state():
    """Create a fresh ServerState and inject it into the tools module."""
    state = ServerState()
    tools.set_state(state)
    return state


def _dipole_wires():
    """Return wire/source kwargs for a half-wave dipole at 146 MHz."""
    # Half-wave dipole along Z axis, ~1.03m total length
    c = 299.792458e6
    freq = 146.0e6
    wavelength = c / freq
    half_length = wavelength / 4  # each arm is quarter-wave

    return {
        "wires": [
            {
                "x1": 0.0, "y1": 0.0, "z1": -half_length,
                "x2": 0.0, "y2": 0.0, "z2": half_length,
                "segments": 11,
                "radius": 0.001,
            }
        ],
        "sources": [
            {
                "wire_index": 0,
                "segment_index": 6,
                "voltage_real": 1.0,
                "voltage_imag": 0.0,
            }
        ],
    }


# =============================================================================
# Task 9.2: Integration tests
# =============================================================================


@pytest.mark.skipif(not PYNEC_AVAILABLE, reason="PyNEC not installed")
class TestEndToEndIntegration:
    """End-to-end integration tests using real PyNEC solver."""

    def setup_method(self):
        """Reset state before each test."""
        _fresh_state()

    def test_end_to_end_dipole_simulation(self):
        """Create dipole → run simulation → get radiation pattern → get impedance.

        Verifies:
        - Dipole produces gain > 0 dBi
        - Impedance resistance is in reasonable range (30-200 ohms)
        - SWR is a finite positive number >= 1.0
        """
        # Create dipole model
        result = tools.create_antenna_model(**_dipole_wires())
        assert result["success"] is True, f"create_antenna_model failed: {result}"
        assert result["data"]["wire_count"] == 1

        # Run simulation at 146 MHz
        result = tools.run_simulation(single_mhz=146.0)
        assert result["success"] is True, f"run_simulation failed: {result}"
        assert result["data"]["frequency_count"] == 1

        # Get radiation pattern
        result = tools.get_radiation_pattern(
            azimuth={"start_deg": 0, "stop_deg": 360, "step_deg": 10},
            elevation={"start_deg": 0, "stop_deg": 180, "step_deg": 10},
        )
        assert result["success"] is True, f"get_radiation_pattern failed: {result}"
        max_gain = result["data"]["max_gain"]["gain_dbi"]
        # A half-wave dipole in free space should produce ~2.15 dBi max gain
        # Allow a wider range for numerical variations
        assert max_gain > 0.0, f"Expected gain > 0 dBi, got {max_gain}"
        assert max_gain < 10.0, f"Unexpectedly high gain: {max_gain} dBi"

        # Get impedance
        result = tools.get_impedance(reference_impedance=50.0)
        assert result["success"] is True, f"get_impedance failed: {result}"
        impedance = result["data"]["impedance"]
        assert len(impedance) == 1

        resistance = impedance[0]["resistance_ohms"]
        swr = impedance[0]["swr"]

        # Dipole impedance should be in reasonable range
        assert 30.0 <= resistance <= 200.0, (
            f"Expected resistance 30-200 ohms, got {resistance}"
        )
        # SWR must be finite and >= 1.0
        assert swr >= 1.0, f"SWR must be >= 1.0, got {swr}"
        assert swr < float("inf"), "SWR must be finite"

    def test_model_replacement_discards_results(self):
        """Create model A → simulate → create model B → verify get_impedance returns error."""
        # Create model A (dipole)
        result = tools.create_antenna_model(**_dipole_wires())
        assert result["success"] is True

        # Run simulation on model A
        result = tools.run_simulation(single_mhz=146.0)
        assert result["success"] is True

        # Verify we can get impedance (results exist)
        result = tools.get_impedance()
        assert result["success"] is True

        # Create model B (different dipole - shorter wire)
        result = tools.create_antenna_model(
            wires=[{
                "x1": 0.0, "y1": 0.0, "z1": -0.25,
                "x2": 0.0, "y2": 0.0, "z2": 0.25,
                "segments": 7,
                "radius": 0.001,
            }],
            sources=[{
                "wire_index": 0,
                "segment_index": 4,
                "voltage_real": 1.0,
                "voltage_imag": 0.0,
            }],
        )
        assert result["success"] is True

        # Now get_impedance should fail (results were discarded)
        result = tools.get_impedance()
        assert result["success"] is False
        assert "error" in result

    def test_multi_frequency_sweep(self):
        """Create dipole → run sweep 144-148 MHz step 1 → verify all 5 frequencies present."""
        # Create dipole
        result = tools.create_antenna_model(**_dipole_wires())
        assert result["success"] is True

        # Run frequency sweep
        result = tools.run_simulation(
            sweep={"start_mhz": 144.0, "stop_mhz": 148.0, "step_mhz": 1.0}
        )
        assert result["success"] is True, f"run_simulation failed: {result}"
        assert result["data"]["frequency_count"] == 5

        # Verify all 5 frequencies are present
        freqs = result["data"]["frequencies_mhz"]
        assert len(freqs) == 5
        expected = [144.0, 145.0, 146.0, 147.0, 148.0]
        for exp_f in expected:
            assert any(abs(f - exp_f) < 0.01 for f in freqs), (
                f"Expected frequency {exp_f} not found in {freqs}"
            )

    def test_error_when_no_model(self):
        """Call run_simulation without creating model → verify error response."""
        result = tools.run_simulation(single_mhz=146.0)
        assert result["success"] is False
        assert "error" in result
        assert "model" in result["error"].lower() or "create" in result["error"].lower()

    def test_error_when_no_simulation(self):
        """Create model → call get_impedance without simulation → verify error response."""
        # Create model
        result = tools.create_antenna_model(**_dipole_wires())
        assert result["success"] is True

        # Try to get impedance without running simulation
        result = tools.get_impedance()
        assert result["success"] is False
        assert "error" in result
        assert "simulation" in result["error"].lower() or "run" in result["error"].lower()

    def test_list_mhz_produces_distinct_impedance(self):
        """Audit finding #9: list_mhz must produce distinct solver results per frequency.

        Verifies that each frequency in an explicit list produces different
        impedance values, proving the solver actually runs at each frequency.
        """
        # Create dipole
        result = tools.create_antenna_model(**_dipole_wires())
        assert result["success"] is True

        # Run with explicit frequency list
        result = tools.run_simulation(list_mhz=[144.0, 146.0, 148.0])
        assert result["success"] is True, f"run_simulation failed: {result}"
        assert result["data"]["frequency_count"] == 3

        # Get impedance and verify distinct values
        result = tools.get_impedance(reference_impedance=50.0)
        assert result["success"] is True, f"get_impedance failed: {result}"
        impedance = result["data"]["impedance"]
        assert len(impedance) == 3

        # Each frequency must have different resistance
        resistances = [round(e["resistance_ohms"], 4) for e in impedance]
        assert len(set(resistances)) == 3, (
            f"Expected 3 distinct resistance values, got {resistances}. "
            f"This indicates the solver is not running at each frequency."
        )

        # Verify frequencies are correct
        freqs = [e["frequency_mhz"] for e in impedance]
        assert freqs == [144.0, 146.0, 148.0]


# =============================================================================
# Task 9.3: Property 3 - Model creation preserves all wires
# =============================================================================


# Strategy for generating valid wire definitions suitable for NEC2.
# NEC2 requires wires with meaningful length and no intersections.
# We generate wires along the Z-axis with varying lengths and positions.
@st.composite
def wire_strategy(draw):
    """Generate a valid wire definition along Z-axis that NEC2 can simulate."""
    # Generate a wire along Z-axis with a random height offset
    z1 = draw(st.floats(min_value=0.01, max_value=1.0, allow_nan=False, allow_infinity=False))
    length = draw(st.floats(min_value=0.1, max_value=2.0, allow_nan=False, allow_infinity=False))
    z2 = z1 + length

    segments = draw(st.integers(min_value=3, max_value=21))
    radius = draw(st.floats(min_value=0.0001, max_value=0.005, allow_nan=False, allow_infinity=False))

    return {
        "x1": 0.0, "y1": 0.0, "z1": z1,
        "x2": 0.0, "y2": 0.0, "z2": z2,
        "segments": segments,
        "radius": radius,
    }


@pytest.mark.skipif(not PYNEC_AVAILABLE, reason="PyNEC not installed")
class TestProperty3ModelCreationPreservesWires:
    """Property 3: Model creation preserves all wires.

    For any valid list of 1-2000 wire definitions, after calling
    create_antenna_model, the resulting model SHALL contain exactly
    that many wires with parameters matching the input.

    **Validates: Requirements 1.1**
    """

    def setup_method(self):
        """Reset state before each test."""
        _fresh_state()

    @given(
        wire_list=st.lists(wire_strategy(), min_size=1, max_size=5)
    )
    @settings(max_examples=50)
    def test_model_creation_preserves_wire_count(self, wire_list):
        """Verify that create_antenna_model reports correct wire_count matching input.

        **Validates: Requirements 1.1**
        """
        _fresh_state()

        # Offset each wire along X-axis to avoid NEC2 geometry intersection errors.
        # Each wire is parallel along Z but at a different X position.
        spaced_wires = []
        for i, w in enumerate(wire_list):
            spaced = dict(w)
            spaced["x1"] = i * 5.0
            spaced["x2"] = i * 5.0
            spaced_wires.append(spaced)

        # Source on first wire, center segment
        first_wire_segments = spaced_wires[0]["segments"]
        center_segment = (first_wire_segments // 2) + 1

        result = tools.create_antenna_model(
            wires=spaced_wires,
            sources=[{
                "wire_index": 0,
                "segment_index": center_segment,
                "voltage_real": 1.0,
                "voltage_imag": 0.0,
            }],
        )

        assert result["success"] is True, f"create_antenna_model failed: {result}"
        assert result["data"]["wire_count"] == len(spaced_wires), (
            f"Expected wire_count={len(spaced_wires)}, got {result['data']['wire_count']}"
        )
        # Verify total segments matches sum of all wire segments
        expected_segments = sum(w["segments"] for w in spaced_wires)
        assert result["data"]["total_segments"] == expected_segments, (
            f"Expected total_segments={expected_segments}, "
            f"got {result['data']['total_segments']}"
        )
