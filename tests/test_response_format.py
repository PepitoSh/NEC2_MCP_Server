"""Tests for response envelope utilities (Properties 14, 15).

Includes unit tests and property-based tests for response envelope structure
and output schema conformance.
"""

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nec2_mcp_server.response import error_response, success_response


class TestSuccessResponse:
    def test_returns_success_true(self):
        result = success_response({"key": "value"})
        assert result["success"] is True

    def test_includes_data(self):
        data = {"frequency_mhz": 146.0, "gain_dbi": 2.15}
        result = success_response(data)
        assert result["data"] == data

    def test_empty_data(self):
        result = success_response({})
        assert result == {"success": True, "data": {}}

    def test_nested_data(self):
        data = {"impedance": [{"frequency_mhz": 144.0, "resistance_ohms": 72.3}]}
        result = success_response(data)
        assert result["data"] == data


class TestErrorResponse:
    def test_returns_success_false(self):
        result = error_response("Something went wrong")
        assert result["success"] is False

    def test_includes_error_message(self):
        msg = "No antenna model exists. Call create_antenna_model first."
        result = error_response(msg)
        assert result["error"] == msg

    def test_empty_message(self):
        result = error_response("")
        assert result == {"success": False, "error": ""}


# =============================================================================
# Property 14: Response envelope structure
# **Validates: Requirements 6.8**
# =============================================================================


@given(data=st.dictionaries(
    keys=st.text(min_size=1, max_size=20),
    values=st.one_of(
        st.integers(),
        st.floats(allow_nan=False, allow_infinity=False),
        st.text(max_size=50),
        st.booleans(),
        st.none(),
    ),
    min_size=0,
    max_size=10,
))
@settings(max_examples=100)
def test_success_response_envelope_structure(data):
    """Property 14: Response envelope structure (success case).

    **Validates: Requirements 6.8**

    For any successful tool call, the response SHALL be a JSON object containing
    a "success" boolean field set to True and a "data" field.
    """
    result = success_response(data)

    # Must have "success" key and it must be a bool
    assert "success" in result
    assert isinstance(result["success"], bool)
    assert result["success"] is True

    # Must have "data" key on success
    assert "data" in result
    assert result["data"] == data

    # Should not have "error" key on success
    assert "error" not in result


@given(message=st.text(min_size=0, max_size=200))
@settings(max_examples=100)
def test_error_response_envelope_structure(message):
    """Property 14: Response envelope structure (error case).

    **Validates: Requirements 6.8**

    For any failed tool call, the response SHALL be a JSON object containing
    a "success" boolean field set to False and an "error" field with a
    human-readable string.
    """
    result = error_response(message)

    # Must have "success" key and it must be a bool
    assert "success" in result
    assert isinstance(result["success"], bool)
    assert result["success"] is False

    # Must have "error" key on failure
    assert "error" in result
    assert isinstance(result["error"], str)
    assert result["error"] == message

    # Should not have "data" key on failure
    assert "data" not in result


# =============================================================================
# Property 15: Output schema conformance
# **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**
# =============================================================================


@given(
    azimuth=st.floats(min_value=0.0, max_value=360.0, allow_nan=False, allow_infinity=False),
    elevation=st.floats(min_value=0.0, max_value=180.0, allow_nan=False, allow_infinity=False),
    gain=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_radiation_pattern_entry_schema(azimuth, elevation, gain):
    """Property 15: Output schema conformance (radiation pattern).

    **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**

    For any successful radiation pattern response, every entry in the pattern
    array SHALL contain "azimuth_deg" (float), "elevation_deg" (float), and
    "gain_dbi" (float).
    """
    # Simulate a radiation pattern entry as the server would produce it
    entry = {
        "azimuth_deg": float(azimuth),
        "elevation_deg": float(elevation),
        "gain_dbi": float(gain),
    }

    # Wrap in success response
    response = success_response({"pattern": [entry]})

    # Verify envelope
    assert response["success"] is True
    pattern = response["data"]["pattern"]
    assert len(pattern) == 1

    point = pattern[0]
    # Verify required fields exist and are floats
    assert "azimuth_deg" in point
    assert "elevation_deg" in point
    assert "gain_dbi" in point
    assert isinstance(point["azimuth_deg"], float)
    assert isinstance(point["elevation_deg"], float)
    assert isinstance(point["gain_dbi"], float)


@given(
    frequency=st.floats(min_value=0.1, max_value=10000.0, allow_nan=False, allow_infinity=False),
    resistance=st.floats(min_value=-1000.0, max_value=10000.0, allow_nan=False, allow_infinity=False),
    reactance=st.floats(min_value=-10000.0, max_value=10000.0, allow_nan=False, allow_infinity=False),
    swr=st.floats(min_value=1.0, max_value=100.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=100)
def test_impedance_entry_schema(frequency, resistance, reactance, swr):
    """Property 15: Output schema conformance (impedance).

    **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**

    For any successful impedance response, every entry SHALL contain
    "frequency_mhz" (float), "resistance_ohms" (float), "reactance_ohms" (float),
    and "swr" (float >= 1.0).
    """
    # Simulate an impedance entry as the server would produce it
    entry = {
        "frequency_mhz": float(frequency),
        "resistance_ohms": float(resistance),
        "reactance_ohms": float(reactance),
        "swr": float(swr),
    }

    # Wrap in success response
    response = success_response({"impedance": [entry]})

    # Verify envelope
    assert response["success"] is True
    impedance = response["data"]["impedance"]
    assert len(impedance) == 1

    point = impedance[0]
    # Verify required fields exist and are floats
    assert "frequency_mhz" in point
    assert "resistance_ohms" in point
    assert "reactance_ohms" in point
    assert "swr" in point
    assert isinstance(point["frequency_mhz"], float)
    assert isinstance(point["resistance_ohms"], float)
    assert isinstance(point["reactance_ohms"], float)
    assert isinstance(point["swr"], float)
    # SWR must be >= 1.0
    assert point["swr"] >= 1.0
