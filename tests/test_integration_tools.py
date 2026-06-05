# Feature: analysis-visualization — Integration tests for end-to-end tool flows
"""Integration tests that exercise full tool call chains:
1. Create dipole → run simulation → get_beamwidth
2. Run simulation with frequency sweep → plot_impedance for each type
3. Run simulation with pattern data → plot_radiation_pattern for polar, rectangular, 3D
4. Create dipole → optimize_antenna with min_swr metric

These tests use real PyNEC simulations (not mocked).
"""

import base64
import math

import pytest

from nec2_mcp_server import tools
from nec2_mcp_server.state import ServerState


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture(autouse=True)
def fresh_state():
    """Reset tools state before each test."""
    state = ServerState()
    tools.set_state(state)
    tools.set_watermark_config(None)
    yield state


# =============================================================================
# Constants: Half-wave dipole at 146 MHz
# =============================================================================

_C = 299.792458e6
_FREQ_MHZ = 146.0
_WAVELENGTH = _C / (_FREQ_MHZ * 1e6)
_DIPOLE_HALF_LEN = _WAVELENGTH / 4  # ~0.513m each side


def _create_dipole():
    """Create a simple half-wave dipole model at 146 MHz."""
    return tools.create_antenna_model(
        wires=[{
            "x1": 0.0, "y1": 0.0, "z1": -_DIPOLE_HALF_LEN,
            "x2": 0.0, "y2": 0.0, "z2": _DIPOLE_HALF_LEN,
            "segments": 11,
            "radius": 0.001,
        }],
        sources=[{
            "wire_index": 0,
            "segment_index": 6,
            "voltage_real": 1.0,
            "voltage_imag": 0.0,
        }],
    )


def _run_single_freq_simulation():
    """Run simulation at a single frequency."""
    return tools.run_simulation(single_mhz=_FREQ_MHZ)


def _run_sweep_simulation():
    """Run simulation with a frequency sweep."""
    return tools.run_simulation(
        sweep={
            "start_mhz": 140.0,
            "stop_mhz": 152.0,
            "step_mhz": 2.0,
        }
    )


def _get_radiation_pattern():
    """Get radiation pattern data."""
    return tools.get_radiation_pattern(
        elevation={"start_deg": 0.0, "stop_deg": 180.0, "step_deg": 10.0},
        azimuth={"start_deg": 0.0, "stop_deg": 350.0, "step_deg": 10.0},
    )


# =============================================================================
# Integration Test 1: Create → Simulate → get_beamwidth
# =============================================================================


class TestBeamwidthIntegration:
    """Integration: create dipole, run simulation, call get_beamwidth."""

    def test_beamwidth_end_to_end(self):
        """Full flow: create dipole → simulate → get pattern → get beamwidth.

        Uses a Z-axis dipole whose H-plane (azimuth sweep) has a clear
        figure-8 pattern with a well-defined main lobe. The E-plane for a
        free-space dipole has its peak at the scan edge (elev=90°), making
        beamwidth detection unreliable — so we test H-plane here.
        """
        _create_dipole()

        result = _run_single_freq_simulation()
        assert result.get("success") is True, f"run_simulation failed: {result}"

        # Use finer step for better beamwidth resolution
        result = tools.get_radiation_pattern(
            elevation={"start_deg": 0.0, "stop_deg": 180.0, "step_deg": 5.0},
            azimuth={"start_deg": 0.0, "stop_deg": 355.0, "step_deg": 5.0},
        )
        assert result.get("success") is True, f"get_radiation_pattern failed: {result}"

        result = tools.get_beamwidth(
            frequency_mhz=_FREQ_MHZ,
            plane="H",
            threshold_db=3.0,
        )
        assert result.get("success") is True, f"get_beamwidth failed: {result}"

        data = result["data"]
        assert "h_plane" in data
        assert data["h_plane"]["beamwidth_deg"] > 0
        assert data["h_plane"]["beamwidth_deg"] < 360


# =============================================================================
# Integration Test 2: Sweep → plot_impedance for each type
# =============================================================================


class TestPlotImpedanceIntegration:
    """Integration: run frequency sweep, plot impedance for all plot types."""

    def test_swr_vs_freq_plot(self):
        """Sweep → plot_impedance(swr_vs_freq) produces valid base64 SVG."""
        _create_dipole()
        _run_sweep_simulation()

        result = tools.plot_impedance(
            plot_type="swr_vs_freq",
            format="svg",
            reference_impedance=50.0,
        )
        assert result.get("success") is True, f"plot_impedance(swr_vs_freq) failed: {result}"
        data = result["data"]
        assert data["mime_type"] == "image/svg+xml"
        # Verify base64 is decodable
        image_bytes = base64.b64decode(data["image_base64"])
        assert len(image_bytes) > 0

    def test_smith_chart_plot(self):
        """Sweep → plot_impedance(smith_chart) produces valid output."""
        _create_dipole()
        _run_sweep_simulation()

        result = tools.plot_impedance(
            plot_type="smith_chart",
            format="svg",
        )
        assert result.get("success") is True, f"plot_impedance(smith_chart) failed: {result}"
        assert result["data"]["mime_type"] == "image/svg+xml"

    def test_z_vs_freq_plot(self):
        """Sweep → plot_impedance(z_vs_freq) produces valid output."""
        _create_dipole()
        _run_sweep_simulation()

        result = tools.plot_impedance(
            plot_type="z_vs_freq",
            format="svg",
        )
        assert result.get("success") is True, f"plot_impedance(z_vs_freq) failed: {result}"
        assert result["data"]["mime_type"] == "image/svg+xml"


# =============================================================================
# Integration Test 3: Pattern → plot_radiation_pattern (polar, rectangular, 3D)
# =============================================================================


class TestPlotRadiationPatternIntegration:
    """Integration: simulate with pattern data, plot for each type."""

    def test_polar_plot(self):
        """Pattern data → plot_radiation_pattern(polar) produces SVG."""
        _create_dipole()
        _run_single_freq_simulation()
        _get_radiation_pattern()

        result = tools.plot_radiation_pattern(
            plot_type="polar",
            frequency_mhz=_FREQ_MHZ,
            plane="both",
            format="svg",
        )
        assert result.get("success") is True, f"polar plot failed: {result}"
        assert result["data"]["mime_type"] == "image/svg+xml"

    def test_rectangular_plot(self):
        """Pattern data → plot_radiation_pattern(rectangular) produces SVG."""
        _create_dipole()
        _run_single_freq_simulation()
        _get_radiation_pattern()

        result = tools.plot_radiation_pattern(
            plot_type="rectangular",
            frequency_mhz=_FREQ_MHZ,
            plane="E",
            format="svg",
        )
        assert result.get("success") is True, f"rectangular plot failed: {result}"
        assert result["data"]["mime_type"] == "image/svg+xml"

    def test_3d_surface_plot(self):
        """Pattern data → plot_radiation_pattern(3d_surface) produces HTML."""
        _create_dipole()
        _run_single_freq_simulation()
        _get_radiation_pattern()

        result = tools.plot_radiation_pattern(
            plot_type="3d_surface",
            frequency_mhz=_FREQ_MHZ,
        )
        assert result.get("success") is True, f"3D surface plot failed: {result}"
        assert result["data"]["content_type"] == "text/html"
        assert len(result["data"]["content"]) > 0


# =============================================================================
# Integration Test 4: Create dipole → optimize_antenna with min_swr
# =============================================================================


class TestOptimizeAntennaIntegration:
    """Integration: create dipole, optimize wire length for min_swr."""

    def test_optimize_min_swr(self):
        """Create dipole → optimize_antenna(min_swr) returns result."""
        _create_dipole()

        result = tools.optimize_antenna(
            parameter={
                "wire_index": 0,
                "property": "z2",
                "bounds": [0.3, 0.7],
            },
            target={
                "metric": "min_swr",
                "frequency_mhz": _FREQ_MHZ,
            },
            tolerance=0.01,
            max_iterations=10,
        )
        assert result.get("success") is True, f"optimize_antenna failed: {result}"

        data = result["data"]
        assert "optimal_value" in data
        assert "achieved_metric" in data
        assert "iterations" in data
        assert data["iterations"] > 0
        # The optimal value should be within bounds
        assert 0.3 <= data["optimal_value"] <= 0.7
