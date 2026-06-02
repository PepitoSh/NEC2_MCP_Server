"""Unit tests for the native JSON serializer module.

Covers serialization with/without simulation results, deserialization round-trip,
error cases (malformed JSON, unsupported version, invalid model data),
SWR computation correctness, and radiation pattern keying.
"""

import json
import math

import pytest

from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ImpedancePoint,
    NativeMetadataInput,
    RadiationPatternData,
    RadiationPatternPoint,
    SimulationResults,
)
from nec2_mcp_server.native_serializer import (
    NativeDocument,
    NativeFormatError,
    _compute_swr,
    deserialize_native,
    serialize_native,
)


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def metadata() -> NativeMetadataInput:
    """Return a simple NativeMetadataInput for testing."""
    return NativeMetadataInput(
        name="Test Dipole",
        description="A half-wave dipole for testing serialization.",
        tags=["dipole", "test", "146mhz"],
    )


@pytest.fixture
def simulation_results() -> SimulationResults:
    """Return a SimulationResults with known values for testing."""
    return SimulationResults(
        frequencies_mhz=[146.0, 147.0],
        impedance_data=[
            ImpedancePoint(
                frequency_mhz=146.0,
                resistance_ohms=72.5,
                reactance_ohms=-1.2,
            ),
            ImpedancePoint(
                frequency_mhz=147.0,
                resistance_ohms=68.0,
                reactance_ohms=5.0,
            ),
        ],
        has_radiation_pattern=True,
        radiation_patterns={
            146.0: RadiationPatternData(
                points=[
                    RadiationPatternPoint(
                        azimuth_deg=0.0, elevation_deg=90.0, gain_dbi=2.15
                    ),
                    RadiationPatternPoint(
                        azimuth_deg=180.0, elevation_deg=90.0, gain_dbi=2.15
                    ),
                ],
                max_gain_dbi=7.8,
                max_gain_azimuth_deg=0.0,
                max_gain_elevation_deg=25.0,
                front_to_back_ratio_db=15.0,
            ),
            147.0: RadiationPatternData(
                points=[
                    RadiationPatternPoint(
                        azimuth_deg=0.0, elevation_deg=90.0, gain_dbi=2.10
                    ),
                ],
                max_gain_dbi=7.5,
                max_gain_azimuth_deg=0.0,
                max_gain_elevation_deg=26.0,
                front_to_back_ratio_db=None,
            ),
        },
    )


# =============================================================================
# Test 1: serialize_native with no simulation results
# =============================================================================


class TestSerializeNoSimulation:
    """Test serialization when simulation results are None."""

    def test_simulation_is_null_in_json(self, dipole_model_input, metadata):
        """serialize_native with simulation=None produces JSON with simulation: null."""
        result = serialize_native(dipole_model_input, metadata, None)
        doc = json.loads(result)

        assert doc["simulation"] is None

    def test_schema_version_present(self, dipole_model_input, metadata):
        """Output has schema_version = '1.0'."""
        result = serialize_native(dipole_model_input, metadata, None)
        doc = json.loads(result)

        assert doc["schema_version"] == "1.0"

    def test_metadata_present(self, dipole_model_input, metadata):
        """Output metadata matches input."""
        result = serialize_native(dipole_model_input, metadata, None)
        doc = json.loads(result)

        assert doc["metadata"]["name"] == "Test Dipole"
        assert doc["metadata"]["description"] == metadata.description
        assert doc["metadata"]["tags"] == ["dipole", "test", "146mhz"]

    def test_model_wires_present(self, dipole_model_input, metadata):
        """Output model section contains wire data."""
        result = serialize_native(dipole_model_input, metadata, None)
        doc = json.loads(result)

        assert len(doc["model"]["wires"]) == 1
        wire = doc["model"]["wires"][0]
        assert wire["segments"] == 11
        assert wire["radius"] == 0.001


# =============================================================================
# Test 2: serialize_native with simulation results
# =============================================================================


class TestSerializeWithSimulation:
    """Test serialization with non-null simulation results."""

    def test_simulation_is_not_null(
        self, dipole_model_input, metadata, simulation_results
    ):
        """serialize_native with results produces non-null simulation."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        assert doc["simulation"] is not None

    def test_impedance_data_present(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Simulation section contains impedance array with swr field."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        impedance = doc["simulation"]["impedance"]
        assert len(impedance) == 2
        assert impedance[0]["frequency_mhz"] == 146.0
        assert impedance[0]["resistance_ohms"] == 72.5
        assert impedance[0]["reactance_ohms"] == -1.2
        assert "swr" in impedance[0]

    def test_radiation_patterns_present(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Simulation section contains radiation_patterns dict."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        patterns = doc["simulation"]["radiation_patterns"]
        assert "146.0" in patterns
        assert "147.0" in patterns

    def test_frequencies_mhz_present(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Simulation section contains frequencies_mhz array."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        assert doc["simulation"]["frequencies_mhz"] == [146.0, 147.0]


# =============================================================================
# Test 3: Round-trip serialize → deserialize
# =============================================================================


class TestRoundTrip:
    """Test that serialize → deserialize preserves model data."""

    def test_round_trip_no_simulation(self, dipole_model_input, metadata):
        """Round-trip without simulation preserves model fields."""
        json_str = serialize_native(dipole_model_input, metadata, None)
        doc = deserialize_native(json_str)

        assert doc.schema_version == "1.0"
        assert doc.simulation is None

        # Compare model input fields
        assert len(doc.model_input.wires) == len(dipole_model_input.wires)
        wire_orig = dipole_model_input.wires[0]
        wire_rt = doc.model_input.wires[0]
        assert wire_rt.x1 == wire_orig.x1
        assert wire_rt.y1 == wire_orig.y1
        assert wire_rt.z1 == wire_orig.z1
        assert wire_rt.x2 == wire_orig.x2
        assert wire_rt.y2 == wire_orig.y2
        assert wire_rt.z2 == wire_orig.z2
        assert wire_rt.segments == wire_orig.segments
        assert wire_rt.radius == wire_orig.radius

        # Compare sources
        assert len(doc.model_input.sources) == len(dipole_model_input.sources)
        src_orig = dipole_model_input.sources[0]
        src_rt = doc.model_input.sources[0]
        assert src_rt.wire_index == src_orig.wire_index
        assert src_rt.segment_index == src_orig.segment_index
        assert src_rt.voltage_real == src_orig.voltage_real
        assert src_rt.voltage_imag == src_orig.voltage_imag

    def test_round_trip_with_simulation(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Round-trip with simulation preserves simulation data."""
        json_str = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = deserialize_native(json_str)

        assert doc.simulation is not None
        assert doc.simulation.frequencies_mhz == [146.0, 147.0]
        assert len(doc.simulation.impedance_data) == 2
        assert doc.simulation.impedance_data[0].frequency_mhz == 146.0
        assert doc.simulation.impedance_data[0].resistance_ohms == 72.5
        assert doc.simulation.impedance_data[0].reactance_ohms == -1.2

    def test_round_trip_metadata(self, dipole_model_input, metadata):
        """Round-trip preserves metadata."""
        json_str = serialize_native(dipole_model_input, metadata, None)
        doc = deserialize_native(json_str)

        assert doc.metadata["name"] == "Test Dipole"
        assert doc.metadata["tags"] == ["dipole", "test", "146mhz"]


# =============================================================================
# Test 4: Malformed JSON error
# =============================================================================


class TestMalformedJsonError:
    """Test that malformed JSON raises NativeFormatError with is_json_error=True."""

    def test_invalid_json_raises_error(self):
        """Malformed JSON raises NativeFormatError."""
        with pytest.raises(NativeFormatError) as exc_info:
            deserialize_native("{not valid json")

        assert exc_info.value.is_json_error is True
        assert "JSON parsing error" in exc_info.value.message

    def test_empty_string_raises_error(self):
        """Empty string raises NativeFormatError."""
        with pytest.raises(NativeFormatError) as exc_info:
            deserialize_native("")

        assert exc_info.value.is_json_error is True


# =============================================================================
# Test 5: Unsupported schema_version error
# =============================================================================


class TestUnsupportedSchemaVersion:
    """Test that unsupported schema_version raises NativeFormatError."""

    def test_version_2_0_raises_error(self):
        """Schema version 2.0 raises NativeFormatError mentioning version."""
        doc = {
            "schema_version": "2.0",
            "metadata": {"name": "x", "description": "y", "tags": ["z"]},
            "model": {"wires": [], "sources": []},
            "simulation": None,
        }
        with pytest.raises(NativeFormatError) as exc_info:
            deserialize_native(json.dumps(doc))

        assert "2.0" in exc_info.value.message
        assert exc_info.value.is_json_error is False

    def test_missing_version_raises_error(self):
        """Missing schema_version raises NativeFormatError."""
        doc = {
            "metadata": {"name": "x", "description": "y", "tags": ["z"]},
            "model": {"wires": [], "sources": []},
            "simulation": None,
        }
        with pytest.raises(NativeFormatError) as exc_info:
            deserialize_native(json.dumps(doc))

        assert exc_info.value.is_json_error is False


# =============================================================================
# Test 6: Invalid model data error
# =============================================================================


class TestInvalidModelData:
    """Test that invalid model data raises NativeFormatError with validation msg."""

    def test_segments_zero_raises_error(self):
        """Model with segments=0 raises NativeFormatError with 'Model validation error'."""
        doc = {
            "schema_version": "1.0",
            "metadata": {"name": "x", "description": "y", "tags": ["z"]},
            "model": {
                "wires": [
                    {
                        "x1": 0.0,
                        "y1": 0.0,
                        "z1": -0.5,
                        "x2": 0.0,
                        "y2": 0.0,
                        "z2": 0.5,
                        "segments": 0,
                        "radius": 0.001,
                    }
                ],
                "sources": [
                    {
                        "wire_index": 0,
                        "segment_index": 1,
                        "voltage_real": 1.0,
                        "voltage_imag": 0.0,
                    }
                ],
            },
            "simulation": None,
        }
        with pytest.raises(NativeFormatError) as exc_info:
            deserialize_native(json.dumps(doc))

        assert "Model validation error" in exc_info.value.message
        assert exc_info.value.is_json_error is False

    def test_missing_wires_raises_error(self):
        """Model with no wires field raises NativeFormatError."""
        doc = {
            "schema_version": "1.0",
            "metadata": {"name": "x", "description": "y", "tags": ["z"]},
            "model": {
                "sources": [
                    {
                        "wire_index": 0,
                        "segment_index": 1,
                        "voltage_real": 1.0,
                        "voltage_imag": 0.0,
                    }
                ],
            },
            "simulation": None,
        }
        with pytest.raises(NativeFormatError) as exc_info:
            deserialize_native(json.dumps(doc))

        assert "Model validation error" in exc_info.value.message


# =============================================================================
# Test 7: SWR computation correctness
# =============================================================================


class TestSwrComputation:
    """Test SWR computation against known values."""

    def test_50_ohm_purely_resistive_swr_is_1(self):
        """50Ω purely resistive gives SWR = 1.0."""
        swr = _compute_swr(50.0, 0.0, z0=50.0)
        assert swr == pytest.approx(1.0, abs=1e-10)

    def test_known_impedance_swr(self):
        """Known R+jX values produce correct SWR via formula."""
        # Z = 100 + j0, Z0 = 50
        # gamma = (100 - 50) / (100 + 50) = 50/150 = 1/3
        # SWR = (1 + 1/3) / (1 - 1/3) = (4/3) / (2/3) = 2.0
        swr = _compute_swr(100.0, 0.0, z0=50.0)
        assert swr == pytest.approx(2.0, abs=1e-10)

    def test_swr_with_reactance(self):
        """SWR with complex impedance Z = 50 + j50, Z0 = 50."""
        # gamma = |((50+50j) - 50) / ((50+50j) + 50)| = |50j / (100+50j)|
        # |50j| = 50, |100+50j| = sqrt(12500) ≈ 111.803
        # gamma ≈ 50 / 111.803 ≈ 0.4472
        # SWR = (1 + 0.4472) / (1 - 0.4472) ≈ 2.618
        swr = _compute_swr(50.0, 50.0, z0=50.0)
        expected_gamma = 50.0 / math.sqrt(100.0**2 + 50.0**2)
        expected_swr = (1.0 + expected_gamma) / (1.0 - expected_gamma)
        assert swr == pytest.approx(expected_swr, rel=1e-10)

    def test_swr_in_serialized_output(
        self, dipole_model_input, metadata, simulation_results
    ):
        """SWR values are included in serialized impedance data."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        # First point: Z = 72.5 - 1.2j, Z0 = 50
        imp0 = doc["simulation"]["impedance"][0]
        expected_swr = _compute_swr(72.5, -1.2, z0=50.0)
        assert imp0["swr"] == pytest.approx(expected_swr, rel=1e-10)


# =============================================================================
# Test 8: Radiation patterns keyed by frequency string
# =============================================================================


class TestRadiationPatternKeying:
    """Test that radiation patterns are keyed by frequency string."""

    def test_patterns_keyed_by_frequency_string(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Radiation patterns use frequency MHz as string key (e.g., '146.0')."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        patterns = doc["simulation"]["radiation_patterns"]
        # Keys should be strings
        assert all(isinstance(k, str) for k in patterns.keys())
        assert "146.0" in patterns
        assert "147.0" in patterns

    def test_pattern_points_structure(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Each pattern entry has correct structure."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        pattern_146 = doc["simulation"]["radiation_patterns"]["146.0"]
        assert "points" in pattern_146
        assert "max_gain_dbi" in pattern_146
        assert "max_gain_azimuth_deg" in pattern_146
        assert "max_gain_elevation_deg" in pattern_146
        assert pattern_146["max_gain_dbi"] == 7.8

        # Check points
        assert len(pattern_146["points"]) == 2
        pt = pattern_146["points"][0]
        assert pt["azimuth_deg"] == 0.0
        assert pt["elevation_deg"] == 90.0
        assert pt["gain_dbi"] == 2.15


# =============================================================================
# Test 9: front_to_back_ratio_db presence in JSON
# =============================================================================


class TestFrontToBackRatio:
    """Test front_to_back_ratio_db presence/absence in JSON."""

    def test_ftb_present_when_set(
        self, dipole_model_input, metadata, simulation_results
    ):
        """When front_to_back_ratio_db is set, it appears in JSON."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        # 146.0 pattern has front_to_back_ratio_db = 15.0
        pattern_146 = doc["simulation"]["radiation_patterns"]["146.0"]
        assert "front_to_back_ratio_db" in pattern_146
        assert pattern_146["front_to_back_ratio_db"] == 15.0

    def test_ftb_absent_when_none(
        self, dipole_model_input, metadata, simulation_results
    ):
        """When front_to_back_ratio_db is None, it is NOT present in JSON."""
        result = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = json.loads(result)

        # 147.0 pattern has front_to_back_ratio_db = None
        pattern_147 = doc["simulation"]["radiation_patterns"]["147.0"]
        assert "front_to_back_ratio_db" not in pattern_147


# =============================================================================
# Test 10: Deserialized simulation has correct objects
# =============================================================================


class TestDeserializedSimulationObjects:
    """Test that deserialized simulation has correct ImpedancePoint and RadiationPatternData."""

    def test_impedance_points_are_correct_type(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Deserialized impedance data contains ImpedancePoint objects."""
        json_str = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = deserialize_native(json_str)

        assert doc.simulation is not None
        for point in doc.simulation.impedance_data:
            assert isinstance(point, ImpedancePoint)

    def test_impedance_values_correct(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Deserialized ImpedancePoint values match originals."""
        json_str = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = deserialize_native(json_str)

        point = doc.simulation.impedance_data[0]
        assert point.frequency_mhz == 146.0
        assert point.resistance_ohms == 72.5
        assert point.reactance_ohms == -1.2

    def test_radiation_patterns_are_correct_type(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Deserialized radiation patterns contain RadiationPatternData objects."""
        json_str = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = deserialize_native(json_str)

        assert doc.simulation is not None
        for freq, pattern in doc.simulation.radiation_patterns.items():
            assert isinstance(freq, float)
            assert isinstance(pattern, RadiationPatternData)

    def test_radiation_pattern_points_correct(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Deserialized RadiationPatternData has correct points."""
        json_str = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = deserialize_native(json_str)

        pattern_146 = doc.simulation.radiation_patterns[146.0]
        assert pattern_146.max_gain_dbi == 7.8
        assert pattern_146.max_gain_azimuth_deg == 0.0
        assert pattern_146.max_gain_elevation_deg == 25.0
        assert pattern_146.front_to_back_ratio_db == 15.0
        assert len(pattern_146.points) == 2
        assert isinstance(pattern_146.points[0], RadiationPatternPoint)
        assert pattern_146.points[0].gain_dbi == 2.15

    def test_deserialized_simulation_has_radiation_pattern_flag(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Deserialized SimulationResults has correct has_radiation_pattern flag."""
        json_str = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = deserialize_native(json_str)

        assert doc.simulation.has_radiation_pattern is True

    def test_deserialized_pattern_without_ftb(
        self, dipole_model_input, metadata, simulation_results
    ):
        """Pattern with front_to_back_ratio_db=None deserializes correctly."""
        json_str = serialize_native(dipole_model_input, metadata, simulation_results)
        doc = deserialize_native(json_str)

        pattern_147 = doc.simulation.radiation_patterns[147.0]
        assert pattern_147.front_to_back_ratio_db is None
        assert pattern_147.max_gain_dbi == 7.5
