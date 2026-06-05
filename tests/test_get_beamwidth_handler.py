"""Unit tests for the get_beamwidth tool handler in tools.py."""

import math

import pytest

from nec2_mcp_server.models import RadiationPatternData, RadiationPatternPoint, SimulationResults, ImpedancePoint
from nec2_mcp_server.state import ServerState
from nec2_mcp_server import tools


def _make_cosine_pattern(freq_mhz: float = 146.0) -> RadiationPatternData:
    """Create a cosine-squared radiation pattern for testing.

    Produces a pattern with:
    - E-plane (elevation sweep at azimuth=0): cos^2(elevation - 90) pattern
    - H-plane (azimuth sweep at elevation=90): cos^2(azimuth) pattern
    - Max gain at azimuth=0, elevation=90
    """
    points = []

    # E-plane: elevation sweep at azimuth=0
    for elev in range(0, 181, 5):
        gain = 10.0 * math.cos(math.radians(elev - 90)) ** 2
        points.append(RadiationPatternPoint(
            azimuth_deg=0.0,
            elevation_deg=float(elev),
            gain_dbi=gain,
        ))

    # H-plane: azimuth sweep at elevation=90
    for az in range(0, 360, 5):
        gain = 10.0 * math.cos(math.radians(az)) ** 2
        points.append(RadiationPatternPoint(
            azimuth_deg=float(az),
            elevation_deg=90.0,
            gain_dbi=gain,
        ))

    return RadiationPatternData(
        points=points,
        max_gain_dbi=10.0,
        max_gain_azimuth_deg=0.0,
        max_gain_elevation_deg=90.0,
        front_to_back_ratio_db=None,
    )


def _setup_state_with_pattern(freq_mhz: float = 146.0) -> ServerState:
    """Create a ServerState with simulation results including radiation pattern."""
    state = ServerState()
    pattern = _make_cosine_pattern(freq_mhz)
    imp = ImpedancePoint(
        frequency_mhz=freq_mhz,
        resistance_ohms=50.0,
        reactance_ohms=0.0,
    )
    state.simulation_results = SimulationResults(
        frequencies_mhz=[freq_mhz],
        impedance_data=[imp],
        has_radiation_pattern=True,
        radiation_patterns={freq_mhz: pattern},
    )
    return state


class TestGetBeamwidthPreconditions:
    """Tests for precondition checks in get_beamwidth handler."""

    def test_no_simulation_results(self):
        """Should return error when no simulation results exist."""
        state = ServerState()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0)
        assert result["success"] is False
        assert "run_simulation" in result["error"]

    def test_no_radiation_pattern_data(self):
        """Should return error when simulation results exist but no pattern data."""
        state = ServerState()
        imp = ImpedancePoint(
            frequency_mhz=146.0,
            resistance_ohms=50.0,
            reactance_ohms=0.0,
        )
        state.simulation_results = SimulationResults(
            frequencies_mhz=[146.0],
            impedance_data=[imp],
            has_radiation_pattern=False,
            radiation_patterns={},
        )
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0)
        assert result["success"] is False
        assert "radiation pattern" in result["error"].lower()

    def test_wrong_frequency(self):
        """Should return error when pattern data not available for requested freq."""
        state = _setup_state_with_pattern(146.0)
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=200.0)
        assert result["success"] is False
        assert "200.000" in result["error"]
        assert "146.000" in result["error"]


class TestGetBeamwidthValidation:
    """Tests for input validation."""

    def test_invalid_plane(self):
        """Should return error for invalid plane value."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0, plane="X")
        assert result["success"] is False

    def test_invalid_threshold_zero(self):
        """Should return error for threshold_db <= 0."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0, threshold_db=0.0)
        assert result["success"] is False

    def test_invalid_threshold_over_40(self):
        """Should return error for threshold_db > 40."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0, threshold_db=41.0)
        assert result["success"] is False

    def test_negative_frequency(self):
        """Should return error for negative frequency."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=-1.0)
        assert result["success"] is False


class TestGetBeamwidthSuccess:
    """Tests for successful beamwidth computation."""

    def test_both_planes(self):
        """Should return E and H plane results when plane='both'."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0, plane="both")
        assert result["success"] is True
        data = result["data"]
        assert data["frequency_mhz"] == 146.0
        assert "e_plane" in data
        assert "h_plane" in data
        assert data["e_plane"]["beamwidth_deg"] > 0
        assert data["h_plane"]["beamwidth_deg"] > 0
        assert data["e_plane"]["directivity_dbi"] == pytest.approx(10.0, abs=0.1)
        assert data["h_plane"]["directivity_dbi"] == pytest.approx(10.0, abs=0.1)

    def test_e_plane_only(self):
        """Should return only E plane result when plane='E'."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0, plane="E")
        assert result["success"] is True
        data = result["data"]
        assert "e_plane" in data
        assert "h_plane" not in data

    def test_h_plane_only(self):
        """Should return only H plane result when plane='H'."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0, plane="H")
        assert result["success"] is True
        data = result["data"]
        assert "h_plane" in data
        assert "e_plane" not in data

    def test_default_threshold_is_3db(self):
        """Default threshold should be 3 dB."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0, plane="E")
        assert result["success"] is True
        # cos^2 pattern 3dB beamwidth ≈ 66.4°
        theoretical = 2 * math.degrees(math.acos(math.sqrt(0.7)))
        assert abs(result["data"]["e_plane"]["beamwidth_deg"] - theoretical) < 2.0

    def test_beam_center_reported(self):
        """Should report beam_center_deg correctly."""
        state = _setup_state_with_pattern()
        tools.set_state(state)
        result = tools.get_beamwidth(frequency_mhz=146.0, plane="E")
        assert result["success"] is True
        # E-plane peak is at elevation=90
        assert result["data"]["e_plane"]["beam_center_deg"] == 90.0


class TestGetBeamwidthFrequencyAutoSelection:
    """Tests for frequency auto-selection logic."""

    def test_auto_select_single_frequency(self):
        """Should auto-select frequency when only one is available."""
        state = _setup_state_with_pattern(146.0)
        tools.set_state(state)
        # Call without specifying frequency_mhz
        result = tools.get_beamwidth(plane="E")
        assert result["success"] is True
        assert result["data"]["frequency_mhz"] == 146.0

    def test_error_multiple_frequencies_no_selection(self):
        """Should error when multiple frequencies and none specified."""
        state = ServerState()
        pattern1 = _make_cosine_pattern(144.0)
        pattern2 = _make_cosine_pattern(146.0)
        imp1 = ImpedancePoint(frequency_mhz=144.0, resistance_ohms=50.0, reactance_ohms=0.0)
        imp2 = ImpedancePoint(frequency_mhz=146.0, resistance_ohms=50.0, reactance_ohms=0.0)
        state.simulation_results = SimulationResults(
            frequencies_mhz=[144.0, 146.0],
            impedance_data=[imp1, imp2],
            has_radiation_pattern=True,
            radiation_patterns={144.0: pattern1, 146.0: pattern2},
        )
        tools.set_state(state)
        result = tools.get_beamwidth(plane="E")
        assert result["success"] is False
        assert "Multiple simulation frequencies" in result["error"]
        assert "144.000" in result["error"]
        assert "146.000" in result["error"]
