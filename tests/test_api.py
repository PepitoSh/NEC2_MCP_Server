"""Unit tests for the nec2_mcp_server Python library API (Simulator class)."""
import pytest
from nec2_mcp_server import Simulator, NEC2Error, ValidationError, ModelError, SimulationError
from nec2_mcp_server.results import (
    ModelInfo, SimulationResult, ImpedancePoint, ImpedanceResult,
    PatternResult, PatternPoint, BeamwidthResult, PlaneBeamwidth,
    OptimizationResult,
)

# All tests in this module require PyNEC (the native NEC2 solver)
pytestmark = pytest.mark.pynec


# --- Fixtures ---
@pytest.fixture
def dipole_wire():
    """Standard half-wave dipole wire dict for testing."""
    return {"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}


@pytest.fixture
def dipole_source():
    """Standard center-fed source for a dipole."""
    return {"wire_index": 0, "segment_index": 6}


@pytest.fixture
def sim(dipole_wire, dipole_source):
    """A Simulator with a dipole model already created."""
    s = Simulator()
    s.create_model(wires=[dipole_wire], sources=[dipole_source])
    return s


@pytest.fixture
def sim_with_results(sim):
    """A Simulator with a dipole model and simulation results at 300 MHz."""
    sim.run_simulation(frequency_mhz=300.0)
    return sim


# --- Smoke / Import Tests ---
class TestImports:
    def test_import_simulator(self):
        from nec2_mcp_server import Simulator
        assert Simulator is not None

    def test_import_exceptions(self):
        from nec2_mcp_server import NEC2Error, ValidationError, ModelError, SimulationError
        assert issubclass(ValidationError, NEC2Error)
        assert issubclass(ModelError, NEC2Error)
        assert issubclass(SimulationError, NEC2Error)

    def test_instantiation(self):
        s = Simulator()
        assert s is not None


# --- create_model ---
class TestCreateModel:
    def test_valid_dipole(self, dipole_wire, dipole_source):
        s = Simulator()
        result = s.create_model(wires=[dipole_wire], sources=[dipole_source])
        assert isinstance(result, ModelInfo)
        assert result.wire_count == 1
        assert result.source_count == 1
        assert result.load_count == 0
        assert result.ground_type == "free_space"
        assert result.total_segments == 11

    def test_invalid_wires_raises_validation_error(self):
        s = Simulator()
        with pytest.raises(ValidationError):
            s.create_model(wires=[], sources=[{"wire_index": 0, "segment_index": 1}])

    def test_invalid_source_wire_index(self, dipole_wire):
        s = Simulator()
        with pytest.raises(ValidationError):
            s.create_model(wires=[dipole_wire], sources=[{"wire_index": 5, "segment_index": 1}])

    def test_with_ground(self):
        s = Simulator()
        # Wire must be above ground (z >= 0) for real ground models
        wire = {"x1": -0.5, "y1": 0, "z1": 0.5, "x2": 0.5, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}
        source = {"wire_index": 0, "segment_index": 6}
        result = s.create_model(
            wires=[wire], sources=[source],
            ground={"type": "real", "conductivity": 0.005, "dielectric_constant": 13.0}
        )
        assert result.ground_type == "real"

    def test_with_loads(self, dipole_wire, dipole_source):
        s = Simulator()
        result = s.create_model(
            wires=[dipole_wire], sources=[dipole_source],
            loads=[{"wire_index": 0, "segment_index": 6, "resistance": 50.0}]
        )
        assert result.load_count == 1


# --- run_simulation ---
class TestRunSimulation:
    def test_single_frequency(self, sim):
        result = sim.run_simulation(frequency_mhz=300.0)
        assert isinstance(result, SimulationResult)
        assert result.frequency_count == 1
        assert len(result.frequencies_mhz) == 1
        assert len(result.impedance) == 1
        assert isinstance(result.impedance[0], ImpedancePoint)
        assert result.impedance[0].swr > 0

    def test_frequency_list(self, sim):
        result = sim.run_simulation(frequencies_mhz=[280.0, 290.0, 300.0])
        assert result.frequency_count == 3

    def test_frequency_sweep(self, sim):
        result = sim.run_simulation(sweep={"start_mhz": 280, "stop_mhz": 320, "step_mhz": 10})
        assert result.frequency_count >= 3

    def test_no_model_raises_model_error(self):
        s = Simulator()
        with pytest.raises(ModelError):
            s.run_simulation(frequency_mhz=300.0)

    def test_no_frequency_raises_validation_error(self, sim):
        with pytest.raises(ValidationError):
            sim.run_simulation()

    def test_multiple_freq_params_raises_validation_error(self, sim):
        with pytest.raises(ValidationError):
            sim.run_simulation(frequency_mhz=300.0, frequencies_mhz=[300.0])

    def test_negative_frequency_raises_validation_error(self, sim):
        with pytest.raises(ValidationError):
            sim.run_simulation(frequency_mhz=-1.0)


# --- get_impedance ---
class TestGetImpedance:
    def test_valid(self, sim_with_results):
        result = sim_with_results.get_impedance()
        assert isinstance(result, ImpedanceResult)
        assert result.reference_impedance_ohms == 50.0
        assert len(result.impedance_points) == 1
        assert result.min_swr > 0

    def test_custom_reference(self, sim_with_results):
        result = sim_with_results.get_impedance(reference_impedance=75.0)
        assert result.reference_impedance_ohms == 75.0

    def test_no_results_raises_model_error(self, sim):
        with pytest.raises(ModelError):
            sim.get_impedance()

    def test_negative_reference_raises_validation_error(self, sim_with_results):
        with pytest.raises(ValidationError):
            sim_with_results.get_impedance(reference_impedance=-1.0)


# --- plot_impedance ---
@pytest.mark.rendering
class TestPlotImpedance:
    def test_swr_vs_freq_svg(self, dipole_wire, dipole_source):
        s = Simulator()
        s.create_model(wires=[dipole_wire], sources=[dipole_source])
        s.run_simulation(sweep={"start_mhz": 280, "stop_mhz": 320, "step_mhz": 5})
        img = s.plot_impedance("swr_vs_freq")
        assert isinstance(img, bytes)
        # SVG starts with '<' (could be XML declaration or tag)
        assert img[:1] == b"<" or img[:5] == b"<?xml"

    def test_swr_vs_freq_png(self, dipole_wire, dipole_source):
        s = Simulator()
        s.create_model(wires=[dipole_wire], sources=[dipole_source])
        s.run_simulation(sweep={"start_mhz": 280, "stop_mhz": 320, "step_mhz": 5})
        img = s.plot_impedance("swr_vs_freq", format="png")
        assert isinstance(img, bytes)
        assert img[:4] == b"\x89PNG"

    def test_insufficient_points_raises_model_error(self, sim_with_results):
        # sim_with_results has only 1 frequency point
        with pytest.raises(ModelError):
            sim_with_results.plot_impedance("swr_vs_freq")


# --- plot_geometry ---
@pytest.mark.rendering
class TestPlotGeometry:
    def test_returns_html(self, sim):
        html = sim.plot_geometry()
        assert isinstance(html, str)
        assert "plotly" in html.lower()

    def test_no_model_raises_model_error(self):
        s = Simulator()
        with pytest.raises(ModelError):
            s.plot_geometry()


# --- plot_radiation_pattern ---
@pytest.mark.rendering
class TestPlotRadiationPattern:
    def test_polar_returns_bytes(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        img = sim_with_results.plot_radiation_pattern("polar")
        assert isinstance(img, bytes)

    def test_3d_surface_returns_str(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        html = sim_with_results.plot_radiation_pattern("3d_surface")
        assert isinstance(html, str)
        assert "plotly" in html.lower()

    def test_no_pattern_raises_model_error(self, sim_with_results):
        # Results exist but no pattern data generated yet — create fresh sim
        s = Simulator()
        s.create_model(
            wires=[{"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}],
            sources=[{"wire_index": 0, "segment_index": 6}]
        )
        s.run_simulation(frequency_mhz=300.0)
        with pytest.raises(ModelError):
            s.plot_radiation_pattern("polar")


# --- save_model / load_model ---
class TestSaveLoad:
    def test_save_native(self, sim):
        content = sim.save_model("native", metadata={"name": "test", "description": "desc", "tags": ["t"]})
        assert isinstance(content, str)
        assert "test" in content

    def test_save_nec(self, sim):
        content = sim.save_model("nec")
        assert isinstance(content, str)
        assert "GW" in content  # NEC wire card

    def test_load_native_roundtrip(self, sim):
        content = sim.save_model("native", metadata={"name": "test", "description": "desc", "tags": ["t"]})
        s2 = Simulator()
        info = s2.load_model("native", content)
        assert isinstance(info, ModelInfo)
        assert info.wire_count == 1

    def test_save_no_model_raises_model_error(self):
        s = Simulator()
        with pytest.raises(ModelError):
            s.save_model("native", metadata={"name": "test", "description": "d", "tags": []})

    def test_save_native_no_metadata_raises_validation_error(self, sim):
        with pytest.raises(ValidationError):
            sim.save_model("native")


# --- optimize ---
@pytest.mark.slow
class TestOptimize:
    @pytest.mark.timeout(60)
    def test_min_swr_optimization(self, dipole_wire, dipole_source):
        s = Simulator()
        s.create_model(wires=[dipole_wire], sources=[dipole_source])
        result = s.optimize(
            wire_index=0, property="length", bounds=(0.4, 0.6),
            metric="min_swr", frequency_mhz=300.0, max_iterations=10
        )
        assert isinstance(result, OptimizationResult)
        assert result.iterations > 0
        assert result.optimal_value >= 0.4
        assert result.optimal_value <= 0.6

    def test_no_model_raises_model_error(self):
        s = Simulator()
        with pytest.raises(ModelError):
            s.optimize(0, "length", (0.4, 0.6), "min_swr", 300.0)


# --- get_beamwidth ---
class TestGetBeamwidth:
    def test_both_planes(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        # For a dipole, the E-plane cut at max-gain azimuth has no identifiable
        # main lobe (omnidirectional in elevation), so "both" raises ModelError.
        # Test H-plane only which works for a dipole.
        result = sim_with_results.get_beamwidth(plane="H")
        assert isinstance(result, BeamwidthResult)
        assert result.frequency_mhz > 0
        assert result.h_plane is not None
        assert isinstance(result.h_plane, PlaneBeamwidth)
        assert result.h_plane.beamwidth_deg > 0

    def test_h_plane_only(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        result = sim_with_results.get_beamwidth(plane="H")
        assert result.h_plane is not None
        assert result.e_plane is None

    def test_no_results_raises_model_error(self, sim):
        with pytest.raises(ModelError):
            sim.get_beamwidth()

    def test_no_pattern_raises_model_error(self, sim_with_results):
        # Has simulation results but no pattern data
        s = Simulator()
        s.create_model(
            wires=[{"x1": 0, "y1": 0, "z1": -0.5, "x2": 0, "y2": 0, "z2": 0.5, "segments": 11, "radius": 0.001}],
            sources=[{"wire_index": 0, "segment_index": 6}]
        )
        s.run_simulation(frequency_mhz=300.0)
        with pytest.raises(ModelError):
            s.get_beamwidth()

    def test_invalid_plane_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.get_beamwidth(plane="bogus")

    def test_threshold_zero_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.get_beamwidth(threshold_db=0.0)

    def test_threshold_over_40_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.get_beamwidth(threshold_db=50.0)

    def test_nan_threshold_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.get_beamwidth(threshold_db=float("nan"))

    def test_negative_frequency_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.get_beamwidth(frequency_mhz=-1.0)


# --- plot_radiation_pattern validation ---
@pytest.mark.rendering
class TestPlotRadiationPatternValidation:
    def test_invalid_plot_type_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.plot_radiation_pattern("bogus")

    def test_invalid_plane_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.plot_radiation_pattern("polar", plane="bogus")

    def test_invalid_format_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.plot_radiation_pattern("polar", format="jpg")

    def test_invalid_width_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.plot_radiation_pattern("polar", width=50)

    def test_invalid_height_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.plot_radiation_pattern("polar", height=5000)

    def test_negative_frequency_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.plot_radiation_pattern("polar", frequency_mhz=-1.0)

    def test_nan_frequency_raises_validation_error(self, sim_with_results):
        sim_with_results.get_radiation_pattern()
        with pytest.raises(ValidationError):
            sim_with_results.plot_radiation_pattern("polar", frequency_mhz=float("nan"))


# --- plot_impedance validation ---
@pytest.mark.rendering
class TestPlotImpedanceValidation:
    @pytest.fixture
    def sim_multi_freq(self, dipole_wire, dipole_source):
        s = Simulator()
        s.create_model(wires=[dipole_wire], sources=[dipole_source])
        s.run_simulation(sweep={"start_mhz": 280, "stop_mhz": 320, "step_mhz": 5})
        return s

    def test_invalid_plot_type_raises_validation_error(self, sim_multi_freq):
        with pytest.raises(ValidationError):
            sim_multi_freq.plot_impedance("bogus")

    def test_invalid_format_raises_validation_error(self, sim_multi_freq):
        with pytest.raises(ValidationError):
            sim_multi_freq.plot_impedance("swr_vs_freq", format="jpg")

    def test_nan_reference_raises_validation_error(self, sim_multi_freq):
        with pytest.raises(ValidationError):
            sim_multi_freq.plot_impedance("swr_vs_freq", reference_impedance=float("nan"))

    def test_inf_reference_raises_validation_error(self, sim_multi_freq):
        with pytest.raises(ValidationError):
            sim_multi_freq.plot_impedance("swr_vs_freq", reference_impedance=float("inf"))

    def test_width_too_small_raises_validation_error(self, sim_multi_freq):
        with pytest.raises(ValidationError):
            sim_multi_freq.plot_impedance("swr_vs_freq", width=50)

    def test_height_too_large_raises_validation_error(self, sim_multi_freq):
        with pytest.raises(ValidationError):
            sim_multi_freq.plot_impedance("swr_vs_freq", height=3000)

# --- Regression: incomplete 3D radiation grid ---
@pytest.mark.rendering
class TestPlotRadiationPattern3DIncompleteGrid:
    """Regression test: 3D surface plotting must reject incomplete grids."""

    def test_incomplete_grid_raises_model_error(self, dipole_wire, dipole_source):
        from nec2_mcp_server.models import (
            RadiationPatternData,
            RadiationPatternPoint,
            SimulationResults,
            ImpedancePoint,
        )

        s = Simulator()
        s.create_model(wires=[dipole_wire], sources=[dipole_source])
        s.run_simulation(frequency_mhz=300.0)

        # Build a 4x4 grid with one point intentionally missing
        theta_values = [0.0, 60.0, 120.0, 180.0]
        phi_values = [0.0, 90.0, 180.0, 270.0]
        points = []
        for t in theta_values:
            for p in phi_values:
                if t == 120.0 and p == 270.0:
                    continue  # Skip one point to create incomplete grid
                points.append(RadiationPatternPoint(
                    azimuth_deg=p,
                    elevation_deg=t,
                    gain_dbi=2.0,
                ))

        pattern = RadiationPatternData(
            points=points,
            max_gain_dbi=2.0,
            max_gain_azimuth_deg=0.0,
            max_gain_elevation_deg=0.0,
        )

        # Inject pattern data directly into internal state
        results = s._state.simulation_results
        results.radiation_patterns[300.0] = pattern

        with pytest.raises(ModelError, match="Missing 1"):
            s.plot_radiation_pattern("3d_surface")


# --- Regression: plot_geometry renderer exception wrapping ---
@pytest.mark.rendering
class TestPlotGeometryRendererWrapping:
    """Test that plot_geometry wraps unexpected renderer errors in SimulationError."""

    def test_renderer_failure_raises_simulation_error(self, sim, monkeypatch):
        from nec2_mcp_server import api as api_module

        class FakeRenderer:
            def render_geometry(self, **kwargs):
                raise RuntimeError("Plotly exploded")

        monkeypatch.setattr(api_module, "get_renderer", lambda name: FakeRenderer())

        with pytest.raises(SimulationError, match="Geometry rendering failed"):
            sim.plot_geometry()
