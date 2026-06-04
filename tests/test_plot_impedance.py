"""Unit tests for the plot_impedance tool handler."""

import base64

import pytest

from nec2_mcp_server.models import (
    ImpedancePoint,
    SimulationResults,
)
from nec2_mcp_server.state import ServerState
from nec2_mcp_server.tools import plot_impedance, set_state


def _make_impedance_state(num_points=10, freq_start=140.0, freq_step=1.0) -> ServerState:
    """Create a ServerState with impedance simulation results.

    Generates synthetic impedance data resembling a resonant antenna
    (resistance near 50 ohms, reactance crossing zero near center frequency).
    """
    state = ServerState()
    impedance_data = []
    frequencies = []

    for i in range(num_points):
        freq = freq_start + i * freq_step
        frequencies.append(freq)
        # Simulate a resonant antenna: R ~50 at center, X crosses zero
        center = freq_start + (num_points - 1) * freq_step / 2.0
        offset = freq - center
        resistance = 50.0 + 5.0 * (offset / 5.0) ** 2
        reactance = 30.0 * (offset / 5.0)
        impedance_data.append(ImpedancePoint(
            frequency_mhz=freq,
            resistance_ohms=resistance,
            reactance_ohms=reactance,
        ))

    state.simulation_results = SimulationResults(
        frequencies_mhz=frequencies,
        impedance_data=impedance_data,
        has_radiation_pattern=False,
        radiation_patterns={},
    )
    return state


class TestPlotImpedancePreconditions:
    """Tests for precondition checks."""

    def test_no_simulation_results(self):
        """Should return error when no simulation results exist."""
        state = ServerState()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq")

        assert result["success"] is False
        assert "run_simulation" in result["error"]

    def test_single_frequency_point_error(self):
        """Should return error when fewer than 2 frequency points."""
        state = ServerState()
        state.simulation_results = SimulationResults(
            frequencies_mhz=[146.0],
            impedance_data=[ImpedancePoint(
                frequency_mhz=146.0,
                resistance_ohms=50.0,
                reactance_ohms=0.0,
            )],
            has_radiation_pattern=False,
            radiation_patterns={},
        )
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq")

        assert result["success"] is False
        assert "2 frequency points" in result["error"]

    def test_zero_frequency_points_error(self):
        """Should return error when no frequency points at all."""
        state = ServerState()
        state.simulation_results = SimulationResults(
            frequencies_mhz=[],
            impedance_data=[],
            has_radiation_pattern=False,
            radiation_patterns={},
        )
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq")

        assert result["success"] is False
        assert "2 frequency points" in result["error"]


class TestPlotImpedanceValidation:
    """Tests for input validation."""

    def test_invalid_plot_type(self):
        """Should return validation error for invalid plot_type."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="invalid")

        assert result["success"] is False

    def test_invalid_format(self):
        """Should return validation error for invalid format."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq", format="gif")

        assert result["success"] is False

    def test_negative_reference_impedance(self):
        """Should return validation error for negative reference impedance."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq", reference_impedance=-50.0)

        assert result["success"] is False

    def test_zero_reference_impedance(self):
        """Should return validation error for zero reference impedance."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq", reference_impedance=0.0)

        assert result["success"] is False


class TestPlotImpedanceSWR:
    """Tests for SWR vs frequency plot."""

    def test_swr_plot_svg_success(self):
        """Should return valid SVG base64 image for SWR plot."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq")

        assert result["success"] is True
        data = result["data"]
        assert "image_base64" in data
        assert data["mime_type"] == "image/svg+xml"
        assert data["dimensions"]["width_px"] == 800
        assert data["dimensions"]["height_px"] == 600
        # Verify base64 is valid
        decoded = base64.b64decode(data["image_base64"])
        assert len(decoded) > 0

    def test_swr_plot_png_success(self):
        """Should return valid PNG base64 image for SWR plot."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq", format="png")

        assert result["success"] is True
        data = result["data"]
        assert data["mime_type"] == "image/png"
        # Verify base64 is valid
        decoded = base64.b64decode(data["image_base64"])
        assert len(decoded) > 0

    def test_swr_plot_custom_reference_impedance(self):
        """Should use custom reference impedance for SWR calculation."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(
            plot_type="swr_vs_freq", reference_impedance=75.0
        )

        assert result["success"] is True
        assert result["data"]["mime_type"] == "image/svg+xml"


class TestPlotImpedanceSmithChart:
    """Tests for Smith chart plot."""

    def test_smith_chart_svg_success(self):
        """Should return valid SVG base64 image for Smith chart."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="smith_chart")

        assert result["success"] is True
        data = result["data"]
        assert "image_base64" in data
        assert data["mime_type"] == "image/svg+xml"
        assert data["dimensions"]["width_px"] > 0
        assert data["dimensions"]["height_px"] > 0
        # Verify base64 is valid
        decoded = base64.b64decode(data["image_base64"])
        assert len(decoded) > 0

    def test_smith_chart_png_success(self):
        """Should return valid PNG for Smith chart."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="smith_chart", format="png")

        assert result["success"] is True
        assert result["data"]["mime_type"] == "image/png"

    def test_smith_chart_custom_reference(self):
        """Should use custom reference impedance for normalization."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(
            plot_type="smith_chart", reference_impedance=75.0
        )

        assert result["success"] is True


class TestPlotImpedanceZVsFreq:
    """Tests for impedance (R + jX) vs frequency plot."""

    def test_z_vs_freq_svg_success(self):
        """Should return valid SVG base64 image for Z vs freq plot."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="z_vs_freq")

        assert result["success"] is True
        data = result["data"]
        assert "image_base64" in data
        assert data["mime_type"] == "image/svg+xml"
        assert data["dimensions"]["width_px"] == 800
        assert data["dimensions"]["height_px"] == 600
        # Verify base64 is valid
        decoded = base64.b64decode(data["image_base64"])
        assert len(decoded) > 0

    def test_z_vs_freq_png_success(self):
        """Should return valid PNG for Z vs freq plot."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="z_vs_freq", format="png")

        assert result["success"] is True
        assert result["data"]["mime_type"] == "image/png"


class TestPlotImpedanceResponseStructure:
    """Tests verifying the response structure meets requirements."""

    def test_response_envelope_success(self):
        """Successful response should have success: true and data field."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq")

        assert "success" in result
        assert result["success"] is True
        assert "data" in result

    def test_response_envelope_error(self):
        """Error response should have success: false and error field."""
        state = ServerState()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq")

        assert "success" in result
        assert result["success"] is False
        assert "error" in result

    def test_data_contains_required_fields(self):
        """Data should contain image_base64, mime_type, and dimensions."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="swr_vs_freq")

        data = result["data"]
        assert "image_base64" in data
        assert "mime_type" in data
        assert "dimensions" in data
        assert "width_px" in data["dimensions"]
        assert "height_px" in data["dimensions"]

    def test_dimensions_are_positive_integers(self):
        """Dimensions should be positive integers."""
        state = _make_impedance_state()
        set_state(state)

        result = plot_impedance(plot_type="z_vs_freq")

        dims = result["data"]["dimensions"]
        assert isinstance(dims["width_px"], int)
        assert isinstance(dims["height_px"], int)
        assert dims["width_px"] > 0
        assert dims["height_px"] > 0

    def test_base64_is_decodable(self):
        """image_base64 should be valid base64-encoded content."""
        state = _make_impedance_state()
        set_state(state)

        for plot_type in ("swr_vs_freq", "smith_chart", "z_vs_freq"):
            result = plot_impedance(plot_type=plot_type)
            assert result["success"] is True
            decoded = base64.b64decode(result["data"]["image_base64"])
            assert len(decoded) > 0
