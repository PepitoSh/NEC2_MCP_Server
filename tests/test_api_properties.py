"""Hypothesis property-based tests for the nec2_mcp_server Python library API.

Tests correctness properties P1-P7 and P10 from the design specification.
"""
import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nec2_mcp_server import Simulator, ValidationError, ModelError, SimulationError
from nec2_mcp_server.results import ModelInfo, SimulationResult, ImpedancePoint

# All tests in this module require PyNEC and use Hypothesis
pytestmark = [pytest.mark.pynec, pytest.mark.property]


# --- Custom strategies ---


@st.composite
def valid_wire(draw):
    """Generate a valid wire definition dict."""
    # Coordinates: keep reasonable range to avoid numerical issues
    x1 = draw(st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False))
    y1 = draw(st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False))
    z1 = draw(st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False))
    x2 = draw(st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False))
    y2 = draw(st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False))
    z2 = draw(st.floats(min_value=-10, max_value=10, allow_nan=False, allow_infinity=False))

    # Ensure wire has non-zero length (not all coords the same)
    # At least one coordinate pair must differ
    assume(abs(x2 - x1) + abs(y2 - y1) + abs(z2 - z1) > 1e-6)

    segments = draw(st.integers(min_value=1, max_value=100))
    radius = draw(st.floats(min_value=1e-6, max_value=0.1, allow_nan=False, allow_infinity=False))

    return {
        "x1": x1, "y1": y1, "z1": z1,
        "x2": x2, "y2": y2, "z2": z2,
        "segments": segments, "radius": radius,
    }


@st.composite
def valid_source(draw, max_wire_index=0, max_segment=11):
    """Generate a valid source definition dict."""
    wire_index = draw(st.integers(min_value=0, max_value=max_wire_index))
    segment_index = draw(st.integers(min_value=1, max_value=max_segment))
    return {"wire_index": wire_index, "segment_index": segment_index}


@st.composite
def valid_model_config(draw):
    """Generate a valid wire+source config (single wire)."""
    wire = draw(valid_wire())
    segments = wire["segments"]
    source = draw(valid_source(max_wire_index=0, max_segment=segments))
    return [wire], [source]


# --- Property 1: State Isolation ---
# Feature: python-library-api, Property 1: State Isolation


class TestP1StateIsolation:
    """Validates: Requirements 1.2"""

    @settings(max_examples=100, deadline=None)
    @given(data=st.data())
    def test_operations_on_one_instance_dont_affect_another(self, data):
        """For any two Simulator instances, operations on one do not affect the other."""
        s1 = Simulator()
        s2 = Simulator()

        # Create a model on s1
        wire = {"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}
        source = {"wire_index": 0, "segment_index": 6}
        s1.create_model(wires=[wire], sources=[source])

        # s2 should still have no model
        assert not s2._state.has_model()
        with pytest.raises(ModelError):
            s2.run_simulation(frequency_mhz=300.0)


# --- Property 2: Valid Model Creation Returns Correct Metadata ---
# Feature: python-library-api, Property 2: Model metadata correctness


class TestP2ModelMetadata:
    """Validates: Requirements 2.2"""

    @settings(max_examples=100, deadline=None)
    @given(config=valid_model_config())
    def test_metadata_matches_input(self, config):
        """For any valid config, ModelInfo counts match the input."""
        wires, sources = config
        s = Simulator()
        try:
            info = s.create_model(wires=wires, sources=sources)
        except (ValidationError, SimulationError):
            # Some generated configs may fail validation at the NEC level
            assume(False)

        assert info.wire_count == len(wires)
        assert info.source_count == len(sources)
        assert info.load_count == 0
        assert info.total_segments == sum(w["segments"] for w in wires)
        assert info.ground_type == "free_space"


# --- Property 3: Invalid Input Raises ValidationError ---
# Feature: python-library-api, Property 3: Invalid input → ValidationError


class TestP3InvalidInput:
    """Validates: Requirements 2.3, 3.5, 4.4, 5.4, 13.5"""

    @settings(max_examples=100, deadline=None)
    @given(
        ref_z=st.floats(max_value=0, allow_nan=False, allow_infinity=False).filter(lambda x: x <= 0)
    )
    def test_non_positive_reference_impedance(self, ref_z):
        """Non-positive reference_impedance raises ValidationError."""
        s = Simulator()
        s.create_model(
            wires=[{"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}],
            sources=[{"wire_index": 0, "segment_index": 6}]
        )
        s.run_simulation(frequency_mhz=300.0)
        with pytest.raises(ValidationError):
            s.get_impedance(reference_impedance=ref_z)

    @settings(max_examples=100, deadline=None)
    @given(
        neg_freq=st.floats(max_value=0, allow_nan=False, allow_infinity=False).filter(lambda x: x <= 0)
    )
    def test_negative_frequency(self, neg_freq):
        """Negative or zero frequency raises ValidationError."""
        s = Simulator()
        s.create_model(
            wires=[{"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}],
            sources=[{"wire_index": 0, "segment_index": 6}]
        )
        with pytest.raises(ValidationError):
            s.run_simulation(frequency_mhz=neg_freq)


# --- Property 4: Model Replacement Discards Results ---
# Feature: python-library-api, Property 4: Model replacement discards results


class TestP4ModelReplacement:
    """Validates: Requirements 2.4"""

    @settings(max_examples=100, deadline=None)
    @given(data=st.data())
    def test_replace_model_discards_results(self, data):
        """Creating a new model discards previous simulation results."""
        s = Simulator()
        wire = {"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}
        source = {"wire_index": 0, "segment_index": 6}
        s.create_model(wires=[wire], sources=[source])
        s.run_simulation(frequency_mhz=300.0)

        # Verify results exist
        assert s._state.has_results()

        # Replace model
        s.create_model(wires=[wire], sources=[source])

        # Results should be gone
        assert not s._state.has_results()
        with pytest.raises(ModelError):
            s.get_impedance()


# --- Property 5: Precondition Enforcement ---
# Feature: python-library-api, Property 5: Precondition enforcement


class TestP5PreconditionEnforcement:
    """Validates: Requirements 3.4, 4.3, 5.3, 6.3, 7.4, 9.3, 10.4, 11.3, 12.3"""

    @settings(max_examples=100, deadline=None)
    @given(data=st.data())
    def test_fresh_simulator_methods_raise_model_error(self, data):
        """All state-dependent methods raise ModelError on fresh Simulator."""
        s = Simulator()

        with pytest.raises(ModelError):
            s.run_simulation(frequency_mhz=300.0)
        with pytest.raises(ModelError):
            s.get_impedance()
        with pytest.raises(ModelError):
            s.get_radiation_pattern()
        with pytest.raises(ModelError):
            s.save_model("native", metadata={"name": "t", "description": "d", "tags": []})
        with pytest.raises(ModelError):
            s.plot_geometry()
        with pytest.raises(ModelError):
            s.optimize(0, "length", (0.4, 0.6), "min_swr", 300.0)


# --- Property 6: Simulation Result Structure ---
# Feature: python-library-api, Property 6: Simulation result structure


class TestP6SimulationResultStructure:
    """Validates: Requirements 3.3"""

    @settings(max_examples=100, deadline=None)
    @given(
        freq=st.floats(min_value=1.0, max_value=3000.0, allow_nan=False, allow_infinity=False)
    )
    def test_single_freq_result_structure(self, freq):
        """run_simulation with single freq returns consistent structure."""
        s = Simulator()
        s.create_model(
            wires=[{"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}],
            sources=[{"wire_index": 0, "segment_index": 6}]
        )
        result = s.run_simulation(frequency_mhz=freq)

        assert result.frequency_count == 1
        assert result.frequency_count == len(result.frequencies_mhz)
        assert result.frequency_count == len(result.impedance)
        assert abs(result.frequencies_mhz[0] - freq) < 1e-6


# --- Property 7: Native Format Round-Trip ---
# Feature: python-library-api, Property 7: Native round-trip


class TestP7NativeRoundTrip:
    """Validates: Requirements 8.8"""

    @settings(max_examples=100, deadline=None)
    @given(data=st.data())
    def test_save_load_preserves_model_info(self, data):
        """save(native) then load preserves ModelInfo fields."""
        s = Simulator()
        wire = {"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}
        source = {"wire_index": 0, "segment_index": 6}
        info1 = s.create_model(wires=[wire], sources=[source])

        content = s.save_model("native", metadata={"name": "test", "description": "d", "tags": ["x"]})

        s2 = Simulator()
        info2 = s2.load_model("native", content)

        assert info1.wire_count == info2.wire_count
        assert info1.source_count == info2.source_count
        assert info1.load_count == info2.load_count
        assert info1.ground_type == info2.ground_type
        assert info1.total_segments == info2.total_segments


# --- Property 10: Frequency Spec Mutual Exclusion ---
# Feature: python-library-api, Property 10: Frequency mutual exclusion


class TestP10FrequencyMutualExclusion:
    """Validates: Requirements 3.1, 3.5"""

    @settings(max_examples=100, deadline=None)
    @given(
        freq=st.floats(min_value=1.0, max_value=3000.0, allow_nan=False, allow_infinity=False),
        freq_list=st.lists(st.floats(min_value=1.0, max_value=3000.0, allow_nan=False, allow_infinity=False), min_size=1, max_size=5),
    )
    def test_multiple_freq_params_raises_validation_error(self, freq, freq_list):
        """Providing more than one frequency spec raises ValidationError."""
        s = Simulator()
        s.create_model(
            wires=[{"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}],
            sources=[{"wire_index": 0, "segment_index": 6}]
        )
        with pytest.raises(ValidationError):
            s.run_simulation(frequency_mhz=freq, frequencies_mhz=freq_list)

    @settings(max_examples=100, deadline=None)
    @given(data=st.data())
    def test_no_freq_params_raises_validation_error(self, data):
        """Providing zero frequency specs raises ValidationError."""
        s = Simulator()
        s.create_model(
            wires=[{"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}],
            sources=[{"wire_index": 0, "segment_index": 6}]
        )
        with pytest.raises(ValidationError):
            s.run_simulation()
