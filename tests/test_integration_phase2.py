# Feature: analysis-visualization — Task 12.4
"""Integration tests for Phase 2 end-to-end tool flows.

These tests exercise the full tool pipeline with real PyNEC simulations:
1. get_beamwidth: create dipole → simulate → get pattern → compute beamwidth
2. plot_impedance: create dipole → sweep → plot all 3 types → validate base64 + dimensions
3. plot_radiation_pattern: create dipole → simulate → get pattern → plot polar/rectangular/3D
4. optimize_antenna: create dipole → optimize wire length for min_swr → validate result fields

Requirements validated: 7.5, 7.6, 7.9, 7.10, 7.11, 7.12
"""

import base64
import math

import pytest

pytest.importorskip("PyNEC", reason="PyNEC required for integration tests")

from nec2_mcp_server import tools
from nec2_mcp_server.state import ServerState


# =============================================================================
# Constants: Half-wave dipole at 146 MHz (Z-axis)
# =============================================================================

_C = 299.792458e6
_FREQ_MHZ = 146.0
_WAVELENGTH = _C / (_FREQ_MHZ * 1e6)
_DIPOLE_HALF_LEN = _WAVELENGTH / 4  # ~0.513m each side


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture(autouse=True)
def fresh_state():
    """Inject a fresh ServerState before each test."""
    state = ServerState()
    tools.set_state(state)
    tools.set_watermark_config(None)
    yield state


# =============================================================================
# Helpers
# =============================================================================


def _create_dipole():
    """Create a simple half-wave dipole model at 146 MHz (along Z-axis)."""
    result = tools.create_antenna_model(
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
    assert result["success"] is True, f"create_antenna_model failed: {result}"
    return result


def _run_single_freq():
    """Run simulation at 146 MHz."""
    result = tools.run_simulation(single_mhz=_FREQ_MHZ)
    assert result["success"] is True, f"run_simulation failed: {result}"
    return result


def _run_sweep():
    """Run simulation as a frequency sweep (140-150 MHz, 1 MHz step)."""
    result = tools.run_simulation(
        sweep={"start_mhz": 140.0, "stop_mhz": 150.0, "step_mhz": 1.0}
    )
    assert result["success"] is True, f"run_simulation (sweep) failed: {result}"
    return result


def _get_pattern():
    """Acquire radiation pattern data for the simulated frequency.

    Uses 5° step for good resolution. Azimuth 0-355° provides a circular
    H-plane cut that works well for beamwidth computation on a Z-axis dipole.
    """
    result = tools.get_radiation_pattern(
        elevation={"start_deg": 0.0, "stop_deg": 180.0, "step_deg": 5.0},
        azimuth={"start_deg": 0.0, "stop_deg": 355.0, "step_deg": 5.0},
    )
    assert result["success"] is True, f"get_radiation_pattern failed: {result}"
    return result


def _is_valid_base64(s: str) -> bool:
    """Return True if s is a valid, non-empty base64 string."""
    try:
        decoded = base64.b64decode(s, validate=True)
        return len(decoded) > 0
    except Exception:
        return False


# =============================================================================
# 1. get_beamwidth integration
# =============================================================================


class TestGetBeamwidthIntegration:
    """Integration: create dipole → simulate → get pattern → get_beamwidth.

    Validates: Requirement 7.11 (get_beamwidth response structure)

    Note: A Z-axis dipole's H-plane (azimuth sweep) has a clear figure-8 pattern
    that works well for beamwidth. The E-plane peak is at the edge of the elevation
    scan (elev=0°), so we test H-plane here which has the main lobe well within
    the circular azimuth range.
    """

    def test_beamwidth_h_plane(self):
        """Full pipeline returns valid beamwidth for H-plane."""
        _create_dipole()
        _run_single_freq()
        _get_pattern()

        result = tools.get_beamwidth(
            frequency_mhz=_FREQ_MHZ,
            plane="H",
            threshold_db=3.0,
        )
        assert result["success"] is True, f"get_beamwidth failed: {result}"

        data = result["data"]
        # Requirement 7.11: plane-specific results
        assert "h_plane" in data
        plane_data = data["h_plane"]
        assert "beamwidth_deg" in plane_data
        assert "beam_center_deg" in plane_data
        assert "directivity_dbi" in plane_data

        # Beamwidth must be positive and less than 360
        assert 0 < plane_data["beamwidth_deg"] < 360
        # Directivity for a dipole: expect ~2 dBi
        assert plane_data["directivity_dbi"] > 0.0

    def test_beamwidth_custom_threshold(self):
        """get_beamwidth with threshold_db=6 produces wider beamwidth than 3 dB."""
        _create_dipole()
        _run_single_freq()
        _get_pattern()

        result_3db = tools.get_beamwidth(
            frequency_mhz=_FREQ_MHZ, plane="H", threshold_db=3.0
        )
        result_6db = tools.get_beamwidth(
            frequency_mhz=_FREQ_MHZ, plane="H", threshold_db=6.0
        )
        assert result_3db["success"] is True
        assert result_6db["success"] is True

        bw_3 = result_3db["data"]["h_plane"]["beamwidth_deg"]
        bw_6 = result_6db["data"]["h_plane"]["beamwidth_deg"]
        # 6 dB beamwidth should be wider (or equal) to 3 dB beamwidth
        assert bw_6 >= bw_3

    def test_beamwidth_frequency_autoselect(self):
        """get_beamwidth with single frequency auto-selects it."""
        _create_dipole()
        _run_single_freq()
        _get_pattern()

        # Don't specify frequency_mhz — should auto-select the only one
        result = tools.get_beamwidth(plane="H", threshold_db=3.0)
        assert result["success"] is True
        assert result["data"]["frequency_mhz"] == _FREQ_MHZ


# =============================================================================
# 2. plot_impedance integration
# =============================================================================


class TestPlotImpedanceIntegration:
    """Integration: create dipole → frequency sweep → plot_impedance.

    Validates: Requirements 7.5, 7.6, 7.9
    - 7.5: success envelope with data field
    - 7.6: error envelope on failure
    - 7.9: 2D plot response has image_base64, mime_type, dimensions
    """

    def test_swr_vs_freq_svg(self):
        """plot_impedance(swr_vs_freq, svg) produces valid base64 SVG with dimensions."""
        _create_dipole()
        _run_sweep()

        result = tools.plot_impedance(
            plot_type="swr_vs_freq",
            format="svg",
            reference_impedance=50.0,
        )
        assert result["success"] is True, f"plot_impedance failed: {result}"

        data = result["data"]
        # Requirement 7.9: image_base64, mime_type, dimensions
        assert "image_base64" in data
        assert "mime_type" in data
        assert "dimensions" in data

        assert data["mime_type"] == "image/svg+xml"
        assert _is_valid_base64(data["image_base64"])

        dims = data["dimensions"]
        assert "width_px" in dims
        assert "height_px" in dims
        assert isinstance(dims["width_px"], int)
        assert isinstance(dims["height_px"], int)
        assert dims["width_px"] > 0
        assert dims["height_px"] > 0

    def test_swr_vs_freq_png(self):
        """plot_impedance(swr_vs_freq, png) produces valid base64 PNG."""
        _create_dipole()
        _run_sweep()

        result = tools.plot_impedance(
            plot_type="swr_vs_freq",
            format="png",
            reference_impedance=50.0,
        )
        assert result["success"] is True, f"plot_impedance (png) failed: {result}"

        data = result["data"]
        assert data["mime_type"] == "image/png"
        assert _is_valid_base64(data["image_base64"])

        # Decode and verify PNG magic bytes
        raw = base64.b64decode(data["image_base64"])
        assert raw[:8] == b"\x89PNG\r\n\x1a\n", "Invalid PNG header"

    def test_smith_chart_svg(self):
        """plot_impedance(smith_chart, svg) produces valid response."""
        _create_dipole()
        _run_sweep()

        result = tools.plot_impedance(
            plot_type="smith_chart",
            format="svg",
            reference_impedance=50.0,
        )
        assert result["success"] is True, f"smith_chart failed: {result}"

        data = result["data"]
        assert data["mime_type"] == "image/svg+xml"
        assert _is_valid_base64(data["image_base64"])
        assert data["dimensions"]["width_px"] > 0
        assert data["dimensions"]["height_px"] > 0

    def test_z_vs_freq_svg(self):
        """plot_impedance(z_vs_freq, svg) produces valid response."""
        _create_dipole()
        _run_sweep()

        result = tools.plot_impedance(
            plot_type="z_vs_freq",
            format="svg",
            reference_impedance=50.0,
        )
        assert result["success"] is True, f"z_vs_freq failed: {result}"

        data = result["data"]
        assert data["mime_type"] == "image/svg+xml"
        assert _is_valid_base64(data["image_base64"])
        assert data["dimensions"]["width_px"] > 0
        assert data["dimensions"]["height_px"] > 0

    def test_plot_impedance_error_no_simulation(self):
        """plot_impedance without simulation returns error (Requirement 7.6)."""
        _create_dipole()
        # No simulation run

        result = tools.plot_impedance(plot_type="swr_vs_freq", format="svg")
        assert result["success"] is False
        assert "error" in result


# =============================================================================
# 3. plot_radiation_pattern integration
# =============================================================================


class TestPlotRadiationPatternIntegration:
    """Integration: create dipole → simulate → get pattern → plot.

    Validates: Requirements 7.9, 7.10
    - 7.9: 2D plots have image_base64, mime_type, dimensions
    - 7.10: 3D surface has content (HTML) and content_type = "text/html"
    """

    def test_polar_plot_svg(self):
        """plot_radiation_pattern(polar, svg) returns valid 2D response."""
        _create_dipole()
        _run_single_freq()
        _get_pattern()

        result = tools.plot_radiation_pattern(
            plot_type="polar",
            frequency_mhz=_FREQ_MHZ,
            plane="both",
            format="svg",
        )
        assert result["success"] is True, f"polar plot failed: {result}"

        data = result["data"]
        assert data["mime_type"] == "image/svg+xml"
        assert _is_valid_base64(data["image_base64"])
        assert data["dimensions"]["width_px"] > 0
        assert data["dimensions"]["height_px"] > 0

        # SVG content should be decodable text
        svg_bytes = base64.b64decode(data["image_base64"])
        svg_text = svg_bytes.decode("utf-8", errors="replace")
        assert "<svg" in svg_text or "<?xml" in svg_text

    def test_polar_plot_png(self):
        """plot_radiation_pattern(polar, png) returns valid PNG."""
        _create_dipole()
        _run_single_freq()
        _get_pattern()

        result = tools.plot_radiation_pattern(
            plot_type="polar",
            frequency_mhz=_FREQ_MHZ,
            plane="E",
            format="png",
        )
        assert result["success"] is True, f"polar png failed: {result}"

        data = result["data"]
        assert data["mime_type"] == "image/png"
        raw = base64.b64decode(data["image_base64"])
        assert raw[:8] == b"\x89PNG\r\n\x1a\n"

    def test_rectangular_plot_svg(self):
        """plot_radiation_pattern(rectangular, svg) returns valid 2D response."""
        _create_dipole()
        _run_single_freq()
        _get_pattern()

        result = tools.plot_radiation_pattern(
            plot_type="rectangular",
            frequency_mhz=_FREQ_MHZ,
            plane="H",
            format="svg",
        )
        assert result["success"] is True, f"rectangular plot failed: {result}"

        data = result["data"]
        assert data["mime_type"] == "image/svg+xml"
        assert _is_valid_base64(data["image_base64"])
        assert data["dimensions"]["width_px"] > 0
        assert data["dimensions"]["height_px"] > 0

    def test_3d_surface_html(self):
        """plot_radiation_pattern(3d_surface) returns self-contained HTML.

        Validates Requirement 7.10: content (HTML string) + content_type = "text/html"
        """
        _create_dipole()
        _run_single_freq()
        _get_pattern()

        result = tools.plot_radiation_pattern(
            plot_type="3d_surface",
            frequency_mhz=_FREQ_MHZ,
        )
        assert result["success"] is True, f"3d_surface failed: {result}"

        data = result["data"]
        # Requirement 7.10
        assert "content" in data
        assert "content_type" in data
        assert data["content_type"] == "text/html"
        assert len(data["content"]) > 0

        # The HTML should be self-contained (no external CDN scripts)
        html = data["content"]
        assert "<html" in html.lower() or "<!doctype" in html.lower()
        # Should contain plotly inline
        assert "Plotly" in html or "plotly" in html


# =============================================================================
# 4. optimize_antenna integration
# =============================================================================


class TestOptimizeAntennaIntegration:
    """Integration: create dipole → optimize_antenna with min_swr.

    Validates: Requirement 7.12
    - optimal_value, achieved_metric, iterations, converged, goal_satisfied
    """

    def test_optimize_min_swr_basic(self):
        """optimize_antenna with min_swr returns all required fields."""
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
            max_iterations=5,
        )
        assert result["success"] is True, f"optimize_antenna failed: {result}"

        data = result["data"]
        # Requirement 7.12: all required fields present
        assert "optimal_value" in data
        assert "achieved_metric" in data
        assert "iterations" in data
        assert "converged" in data
        assert "goal_satisfied" in data

        # Type checks
        assert isinstance(data["optimal_value"], float)
        assert isinstance(data["achieved_metric"], (int, float))
        assert isinstance(data["iterations"], int)
        assert isinstance(data["converged"], bool)

        # iterations must be > 0
        assert data["iterations"] > 0

        # optimal_value must be within bounds
        assert 0.3 <= data["optimal_value"] <= 0.7

        # achieved_metric (SWR) should be >= 1.0 for a valid result
        assert data["achieved_metric"] >= 1.0

        # goal_satisfied should be None when no threshold provided
        assert data["goal_satisfied"] is None

    def test_optimize_with_threshold(self):
        """optimize_antenna with threshold returns goal_satisfied boolean."""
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
                "threshold": 3.0,
            },
            tolerance=0.01,
            max_iterations=5,
        )
        assert result["success"] is True, f"optimize_antenna (threshold) failed: {result}"

        data = result["data"]
        # goal_satisfied must be a boolean when threshold is provided
        assert isinstance(data["goal_satisfied"], bool)

        # If SWR <= 3.0, goal is satisfied
        if data["achieved_metric"] <= 3.0:
            assert data["goal_satisfied"] is True
        else:
            assert data["goal_satisfied"] is False

    def test_optimize_converged_field(self):
        """optimize_antenna with loose tolerance converges quickly."""
        _create_dipole()

        # Use a very loose tolerance so it should converge quickly
        result = tools.optimize_antenna(
            parameter={
                "wire_index": 0,
                "property": "z2",
                "bounds": [0.4, 0.6],
            },
            target={
                "metric": "min_swr",
                "frequency_mhz": _FREQ_MHZ,
            },
            tolerance=0.1,  # Very loose - should converge in 1-2 iterations
            max_iterations=5,
        )
        assert result["success"] is True, f"optimize_antenna (converge) failed: {result}"

        data = result["data"]
        # With loose tolerance and small bounds (0.2m range), should converge
        assert data["converged"] is True
        assert data["iterations"] > 0

    def test_optimize_error_no_model(self):
        """optimize_antenna without model returns error (Requirement 7.6)."""
        # Don't create a model - fresh state has no model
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
            max_iterations=3,
        )
        assert result["success"] is False
        assert "error" in result
