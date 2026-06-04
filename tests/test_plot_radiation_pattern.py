"""Unit tests for the plot_radiation_pattern tool handler."""

import base64
import math
from unittest.mock import patch

import pytest

from nec2_mcp_server.models import (
    RadiationPatternData,
    RadiationPatternPoint,
    SimulationResults,
)
from nec2_mcp_server.renderers.protocol import PlotResult2D, PlotResult3D
from nec2_mcp_server.state import ServerState
from nec2_mcp_server.tools import plot_radiation_pattern, set_state


def _make_pattern_data(
    theta_values=None, phi_values=None, gain_func=None
) -> RadiationPatternData:
    """Create synthetic radiation pattern data for testing.

    Args:
        theta_values: List of theta (elevation) angles. Defaults to 0-180 step 5.
        phi_values: List of phi (azimuth) angles. Defaults to 0-355 step 5.
        gain_func: Function(theta, phi) -> gain_dbi. Defaults to cos(theta) pattern.

    Returns:
        RadiationPatternData with all grid points filled.
    """
    if theta_values is None:
        theta_values = list(range(0, 181, 5))
    if phi_values is None:
        phi_values = list(range(0, 360, 5))
    if gain_func is None:
        # Simple cosine pattern peaking at theta=90, phi=0
        def gain_func(theta, phi):
            return 7.0 * math.cos(math.radians(theta - 90)) ** 2

    points = []
    max_gain = -999.0
    max_az = 0.0
    max_el = 0.0
    for t in theta_values:
        for p in phi_values:
            g = gain_func(t, p)
            points.append(RadiationPatternPoint(
                azimuth_deg=float(p),
                elevation_deg=float(t),
                gain_dbi=g,
            ))
            if g > max_gain:
                max_gain = g
                max_az = float(p)
                max_el = float(t)

    return RadiationPatternData(
        points=points,
        max_gain_dbi=max_gain,
        max_gain_azimuth_deg=max_az,
        max_gain_elevation_deg=max_el,
    )


def _make_state_with_pattern(freq=146.0, pattern_data=None) -> ServerState:
    """Create a ServerState with simulation results containing pattern data."""
    if pattern_data is None:
        pattern_data = _make_pattern_data()

    state = ServerState()
    state.simulation_results = SimulationResults(
        frequencies_mhz=[freq],
        impedance_data=[],
        has_radiation_pattern=True,
        radiation_patterns={freq: pattern_data},
    )
    return state


class TestPlotRadiationPatternPreconditions:
    """Tests for precondition checks."""

    def test_no_simulation_results(self):
        """Should return error when no simulation results exist."""
        state = ServerState()
        set_state(state)

        result = plot_radiation_pattern(plot_type="polar")

        assert result["success"] is False
        assert "run_simulation" in result["error"]

    def test_no_pattern_data(self):
        """Should return error when results exist but no pattern data."""
        state = ServerState()
        state.simulation_results = SimulationResults(
            frequencies_mhz=[146.0],
            impedance_data=[],
            has_radiation_pattern=False,
            radiation_patterns={},
        )
        set_state(state)

        result = plot_radiation_pattern(plot_type="polar")

        assert result["success"] is False
        assert "radiation pattern data" in result["error"].lower()

    def test_frequency_not_found(self):
        """Should return error with available frequencies when freq not found."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(plot_type="polar", frequency_mhz=432.0)

        assert result["success"] is False
        assert "432.000" in result["error"]
        assert "146.000" in result["error"]

    def test_multiple_frequencies_no_selection(self):
        """Should return error when multiple freqs exist but none specified."""
        pattern1 = _make_pattern_data()
        pattern2 = _make_pattern_data()
        state = ServerState()
        state.simulation_results = SimulationResults(
            frequencies_mhz=[146.0, 147.0],
            impedance_data=[],
            has_radiation_pattern=True,
            radiation_patterns={146.0: pattern1, 147.0: pattern2},
        )
        set_state(state)

        result = plot_radiation_pattern(plot_type="polar")

        assert result["success"] is False
        assert "frequency_mhz" in result["error"].lower() or "Specify" in result["error"]

    def test_single_frequency_auto_selected(self):
        """Should auto-select frequency when only one exists."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(plot_type="polar")

        assert result["success"] is True


class TestPlotRadiationPatternValidation:
    """Tests for input validation."""

    def test_invalid_plot_type(self):
        """Should return validation error for invalid plot_type."""
        state = _make_state_with_pattern()
        set_state(state)

        result = plot_radiation_pattern(plot_type="invalid")

        assert result["success"] is False

    def test_invalid_frequency_negative(self):
        """Should return validation error for negative frequency."""
        state = _make_state_with_pattern()
        set_state(state)

        result = plot_radiation_pattern(plot_type="polar", frequency_mhz=-5.0)

        assert result["success"] is False

    def test_invalid_format(self):
        """Should return validation error for invalid format."""
        state = _make_state_with_pattern()
        set_state(state)

        result = plot_radiation_pattern(plot_type="polar", format="gif")

        assert result["success"] is False


class TestPlotRadiationPattern2D:
    """Tests for 2D (polar/rectangular) pattern plots."""

    def test_polar_e_plane_success(self):
        """Should return valid base64 image for polar E-plane plot."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="polar", frequency_mhz=146.0, plane="E"
        )

        assert result["success"] is True
        data = result["data"]
        assert "image_base64" in data
        assert data["mime_type"] in ("image/svg+xml", "image/png")
        assert data["dimensions"]["width_px"] > 0
        assert data["dimensions"]["height_px"] > 0
        # Verify base64 is valid
        base64.b64decode(data["image_base64"])

    def test_polar_h_plane_success(self):
        """Should return valid base64 image for polar H-plane plot."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="polar", frequency_mhz=146.0, plane="H"
        )

        assert result["success"] is True
        data = result["data"]
        assert "image_base64" in data
        assert data["mime_type"] in ("image/svg+xml", "image/png")

    def test_polar_both_planes_success(self):
        """Should return valid image when plane='both'."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="polar", frequency_mhz=146.0, plane="both"
        )

        assert result["success"] is True
        data = result["data"]
        assert "image_base64" in data

    def test_rectangular_success(self):
        """Should return valid base64 image for rectangular plot."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="rectangular", frequency_mhz=146.0, plane="E"
        )

        assert result["success"] is True
        data = result["data"]
        assert "image_base64" in data
        assert data["mime_type"] in ("image/svg+xml", "image/png")
        assert data["dimensions"]["width_px"] > 0
        assert data["dimensions"]["height_px"] > 0

    def test_png_format(self):
        """Should return PNG when format='png'."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="polar", frequency_mhz=146.0, plane="E", format="png"
        )

        assert result["success"] is True
        assert result["data"]["mime_type"] == "image/png"

    def test_svg_format_default(self):
        """Should return SVG by default."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="polar", frequency_mhz=146.0, plane="E"
        )

        assert result["success"] is True
        assert result["data"]["mime_type"] == "image/svg+xml"


class TestPlotRadiationPattern3D:
    """Tests for 3D surface pattern plots."""

    def test_3d_surface_success(self):
        """Should return valid HTML for 3D surface plot."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="3d_surface", frequency_mhz=146.0
        )

        assert result["success"] is True
        data = result["data"]
        assert "content" in data
        assert data["content_type"] == "text/html"
        assert len(data["content"]) > 0

    def test_3d_insufficient_theta(self):
        """Should return error when fewer than 4 theta values."""
        # Only 3 theta values
        pattern = _make_pattern_data(
            theta_values=[0, 45, 90],
            phi_values=list(range(0, 360, 5)),
        )
        state = _make_state_with_pattern(freq=146.0, pattern_data=pattern)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="3d_surface", frequency_mhz=146.0
        )

        assert result["success"] is False
        assert "3 theta" in result["error"]

    def test_3d_insufficient_phi(self):
        """Should return error when fewer than 4 phi values."""
        # Only 3 phi values
        pattern = _make_pattern_data(
            theta_values=list(range(0, 181, 5)),
            phi_values=[0, 120, 240],
        )
        state = _make_state_with_pattern(freq=146.0, pattern_data=pattern)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="3d_surface", frequency_mhz=146.0
        )

        assert result["success"] is False
        assert "3 phi" in result["error"]

    def test_3d_incomplete_grid_error(self):
        """Should return error when pattern doesn't form a complete grid."""
        # Create pattern with missing points
        theta_values = list(range(0, 181, 45))  # 5 thetas
        phi_values = list(range(0, 360, 90))    # 4 phis

        points = []
        for t in theta_values:
            for p in phi_values:
                # Skip one point to make it incomplete
                if t == 90 and p == 180:
                    continue
                points.append(RadiationPatternPoint(
                    azimuth_deg=float(p),
                    elevation_deg=float(t),
                    gain_dbi=5.0,
                ))

        pattern = RadiationPatternData(
            points=points,
            max_gain_dbi=5.0,
            max_gain_azimuth_deg=0.0,
            max_gain_elevation_deg=0.0,
        )
        state = _make_state_with_pattern(freq=146.0, pattern_data=pattern)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="3d_surface", frequency_mhz=146.0
        )

        assert result["success"] is False
        assert "rectangular grid" in result["error"].lower() or "Missing" in result["error"]

    def test_3d_minimum_valid_grid(self):
        """Should succeed with exactly 4×4 grid (minimum valid)."""
        pattern = _make_pattern_data(
            theta_values=[0, 60, 120, 180],
            phi_values=[0, 90, 180, 270],
        )
        state = _make_state_with_pattern(freq=146.0, pattern_data=pattern)
        set_state(state)

        result = plot_radiation_pattern(
            plot_type="3d_surface", frequency_mhz=146.0
        )

        assert result["success"] is True
        assert result["data"]["content_type"] == "text/html"

    def test_3d_auto_frequency_selection(self):
        """Should auto-select frequency for 3D when only one exists."""
        state = _make_state_with_pattern(freq=146.0)
        set_state(state)

        result = plot_radiation_pattern(plot_type="3d_surface")

        assert result["success"] is True
        assert result["data"]["content_type"] == "text/html"
