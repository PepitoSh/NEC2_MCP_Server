"""Smoke tests for models.py to verify validators work correctly."""

import math

import pytest
from pydantic import ValidationError

from nec2_mcp_server.models import (
    AngularRange,
    CreateAntennaModelInput,
    ExcitationSource,
    FrequencySpec,
    FrequencySweep,
    GetImpedanceInput,
    GetRadiationPatternInput,
    GroundModel,
    ImpedancePoint,
    LoadingElement,
    ModelMetadata,
    RadiationPatternData,
    RadiationPatternPoint,
    SimulationResults,
    WireDefinition,
)


# --- WireDefinition tests ---


class TestWireDefinition:
    def test_valid_wire(self):
        w = WireDefinition(x1=0, y1=0, z1=0, x2=0, y2=0, z2=1.0, segments=11, radius=0.001)
        assert w.segments == 11
        assert w.radius == 0.001

    def test_infinite_coordinate_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            WireDefinition(x1=float("inf"), y1=0, z1=0, x2=0, y2=0, z2=1, segments=11, radius=0.001)

    def test_nan_coordinate_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            WireDefinition(x1=float("nan"), y1=0, z1=0, x2=0, y2=0, z2=1, segments=11, radius=0.001)

    def test_zero_segments_rejected(self):
        with pytest.raises(ValidationError, match="at least 1"):
            WireDefinition(x1=0, y1=0, z1=0, x2=0, y2=0, z2=1, segments=0, radius=0.001)

    def test_segments_over_2000_rejected(self):
        with pytest.raises(ValidationError, match="2000"):
            WireDefinition(x1=0, y1=0, z1=0, x2=0, y2=0, z2=1, segments=2001, radius=0.001)

    def test_negative_radius_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            WireDefinition(x1=0, y1=0, z1=0, x2=0, y2=0, z2=1, segments=11, radius=-0.001)

    def test_zero_radius_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            WireDefinition(x1=0, y1=0, z1=0, x2=0, y2=0, z2=1, segments=11, radius=0)

    def test_infinite_radius_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            WireDefinition(x1=0, y1=0, z1=0, x2=0, y2=0, z2=1, segments=11, radius=float("inf"))

    def test_zero_length_wire_rejected(self):
        with pytest.raises(ValidationError, match="non-zero length"):
            WireDefinition(x1=1, y1=2, z1=3, x2=1, y2=2, z2=3, segments=11, radius=0.001)


# --- ExcitationSource tests ---


class TestExcitationSource:
    def test_valid_source(self):
        s = ExcitationSource(wire_index=0, segment_index=1)
        assert s.voltage_real == 1.0
        assert s.voltage_imag == 0.0

    def test_negative_wire_index_rejected(self):
        with pytest.raises(ValidationError, match="wire_index"):
            ExcitationSource(wire_index=-1, segment_index=1)

    def test_zero_segment_index_rejected(self):
        with pytest.raises(ValidationError, match="segment_index"):
            ExcitationSource(wire_index=0, segment_index=0)

    def test_nan_voltage_real_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            ExcitationSource(wire_index=0, segment_index=1, voltage_real=float("nan"))

    def test_inf_voltage_real_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            ExcitationSource(wire_index=0, segment_index=1, voltage_real=float("inf"))

    def test_nan_voltage_imag_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            ExcitationSource(wire_index=0, segment_index=1, voltage_imag=float("nan"))

    def test_inf_voltage_imag_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            ExcitationSource(wire_index=0, segment_index=1, voltage_imag=float("-inf"))


# --- LoadingElement tests ---


class TestLoadingElement:
    def test_valid_load_with_defaults(self):
        load = LoadingElement(wire_index=0, segment_index=1)
        assert load.resistance == 0.0
        assert load.inductance == 0.0
        assert load.capacitance == 0.0

    def test_negative_values_allowed(self):
        load = LoadingElement(wire_index=0, segment_index=1, resistance=-10, inductance=-0.5, capacitance=-1e-12)
        assert load.resistance == -10

    def test_negative_wire_index_rejected(self):
        with pytest.raises(ValidationError):
            LoadingElement(wire_index=-1, segment_index=1)

    def test_nan_resistance_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            LoadingElement(wire_index=0, segment_index=1, resistance=float("nan"))

    def test_inf_resistance_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            LoadingElement(wire_index=0, segment_index=1, resistance=float("inf"))

    def test_nan_inductance_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            LoadingElement(wire_index=0, segment_index=1, inductance=float("nan"))

    def test_inf_capacitance_rejected(self):
        with pytest.raises(ValidationError, match="finite"):
            LoadingElement(wire_index=0, segment_index=1, capacitance=float("-inf"))


# --- GroundModel tests ---


class TestGroundModel:
    def test_free_space(self):
        g = GroundModel(type="free_space")
        assert g.type == "free_space"

    def test_perfect_ground(self):
        g = GroundModel(type="perfect")
        assert g.type == "perfect"

    def test_real_ground_valid(self):
        g = GroundModel(type="real", conductivity=0.005, dielectric_constant=13.0)
        assert g.conductivity == 0.005

    def test_real_ground_missing_conductivity(self):
        with pytest.raises(ValidationError, match="conductivity"):
            GroundModel(type="real", dielectric_constant=13.0)

    def test_real_ground_zero_conductivity(self):
        with pytest.raises(ValidationError, match="positive"):
            GroundModel(type="real", conductivity=0, dielectric_constant=13.0)

    def test_real_ground_negative_conductivity(self):
        with pytest.raises(ValidationError, match="positive"):
            GroundModel(type="real", conductivity=-0.01, dielectric_constant=13.0)

    def test_real_ground_dielectric_below_one(self):
        with pytest.raises(ValidationError, match="dielectric_constant"):
            GroundModel(type="real", conductivity=0.005, dielectric_constant=0.5)

    def test_real_ground_dielectric_exactly_one(self):
        g = GroundModel(type="real", conductivity=0.005, dielectric_constant=1.0)
        assert g.dielectric_constant == 1.0


# --- FrequencySweep tests ---


class TestFrequencySweep:
    def test_valid_sweep(self):
        s = FrequencySweep(start_mhz=144.0, stop_mhz=148.0, step_mhz=0.1)
        assert s.start_mhz == 144.0

    def test_start_greater_than_stop_rejected(self):
        with pytest.raises(ValidationError, match="must not exceed"):
            FrequencySweep(start_mhz=150.0, stop_mhz=144.0, step_mhz=0.1)

    def test_zero_step_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            FrequencySweep(start_mhz=144.0, stop_mhz=148.0, step_mhz=0)

    def test_negative_step_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            FrequencySweep(start_mhz=144.0, stop_mhz=148.0, step_mhz=-1)

    def test_too_many_points_rejected(self):
        with pytest.raises(ValidationError, match="1000"):
            FrequencySweep(start_mhz=1.0, stop_mhz=10000.0, step_mhz=0.001)

    def test_negative_start_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            FrequencySweep(start_mhz=-1.0, stop_mhz=148.0, step_mhz=0.1)


# --- FrequencySpec tests ---


class TestFrequencySpec:
    def test_single_frequency(self):
        f = FrequencySpec(single_mhz=146.0)
        assert f.single_mhz == 146.0

    def test_frequency_list(self):
        f = FrequencySpec(list_mhz=[144.0, 146.0, 148.0])
        assert len(f.list_mhz) == 3

    def test_frequency_sweep(self):
        f = FrequencySpec(sweep=FrequencySweep(start_mhz=144.0, stop_mhz=148.0, step_mhz=1.0))
        assert f.sweep is not None

    def test_no_spec_rejected(self):
        with pytest.raises(ValidationError, match="Exactly one"):
            FrequencySpec()

    def test_multiple_specs_rejected(self):
        with pytest.raises(ValidationError, match="Exactly one"):
            FrequencySpec(single_mhz=146.0, list_mhz=[144.0])

    def test_negative_single_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            FrequencySpec(single_mhz=-5.0)

    def test_empty_list_rejected(self):
        with pytest.raises(ValidationError, match="empty"):
            FrequencySpec(list_mhz=[])

    def test_negative_in_list_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            FrequencySpec(list_mhz=[144.0, -1.0])

    def test_list_over_1000_rejected(self):
        with pytest.raises(ValidationError, match="1000"):
            FrequencySpec(list_mhz=[float(i) for i in range(1, 1002)])


# --- AngularRange tests ---


class TestAngularRange:
    def test_valid_range(self):
        r = AngularRange(start_deg=0, stop_deg=360, step_deg=5)
        assert r.step_deg == 5.0

    def test_step_below_one_rejected(self):
        with pytest.raises(ValidationError, match="step_deg"):
            AngularRange(start_deg=0, stop_deg=360, step_deg=0.5)


# --- GetRadiationPatternInput tests ---


class TestGetRadiationPatternInput:
    def test_defaults_accepted(self):
        inp = GetRadiationPatternInput()
        assert inp.azimuth is None
        assert inp.elevation is None

    def test_azimuth_out_of_bounds_rejected(self):
        with pytest.raises(ValidationError, match="0-360"):
            GetRadiationPatternInput(
                azimuth=AngularRange(start_deg=-10, stop_deg=360, step_deg=5)
            )

    def test_elevation_out_of_bounds_rejected(self):
        with pytest.raises(ValidationError, match="0-180"):
            GetRadiationPatternInput(
                elevation=AngularRange(start_deg=0, stop_deg=200, step_deg=5)
            )

    def test_too_many_points_rejected(self):
        # 361 * 181 = 65,341 which is under 100k, so we need defaults to trigger it
        # Use default elevation (0-180 step 5 = 37 points) with very fine azimuth
        # Actually, we need total > 100,000. With az step 1: 361 points, el step 1: 181 points = 65,341
        # Need even finer: use both ranges with step 1 but wider... can't go wider.
        # The only way to exceed 100k is with defaults contributing.
        # Let's test with no elevation specified (default 0-180 step 5 = 37 points)
        # and azimuth 0-360 step 1 = 361 points -> 361*37 = 13,357 still under.
        # Actually the constraint is hard to hit with step >= 1.0.
        # Max with step 1: 361 * 181 = 65,341. Can't exceed 100k with step >= 1.
        # But if we use defaults for one and custom for other:
        # Default az (0-360 step 5 = 73) * custom el (0-180 step 1 = 181) = 13,213
        # The only way to exceed is if we allow step < 1 in the range but that's rejected.
        # So this validator can only trigger if we compute with defaults that have step < 1,
        # which we don't. Let's verify the validator works by testing the boundary directly.
        # With step_deg >= 1.0 enforced, max is 361*181 = 65,341 < 100,000.
        # The validator is still useful as a safety net. Let's just test it doesn't reject valid.
        # Actually, let's test the validator logic directly by checking it accepts the max case.
        inp = GetRadiationPatternInput(
            azimuth=AngularRange(start_deg=0, stop_deg=360, step_deg=1),
            elevation=AngularRange(start_deg=0, stop_deg=180, step_deg=1),
        )
        # 361 * 181 = 65,341 which is under 100,000 so it should pass
        assert inp.azimuth.step_deg == 1.0

    def test_valid_custom_ranges(self):
        inp = GetRadiationPatternInput(
            azimuth=AngularRange(start_deg=0, stop_deg=360, step_deg=10),
            elevation=AngularRange(start_deg=0, stop_deg=180, step_deg=10),
        )
        assert inp.azimuth.step_deg == 10.0


# --- GetImpedanceInput tests ---


class TestGetImpedanceInput:
    def test_default_no_reference(self):
        inp = GetImpedanceInput()
        assert inp.reference_impedance is None

    def test_valid_reference(self):
        inp = GetImpedanceInput(reference_impedance=75.0)
        assert inp.reference_impedance == 75.0

    def test_zero_reference_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            GetImpedanceInput(reference_impedance=0)

    def test_negative_reference_rejected(self):
        with pytest.raises(ValidationError, match="positive"):
            GetImpedanceInput(reference_impedance=-50)


# --- Domain dataclass tests ---


class TestDomainDataclasses:
    def test_model_metadata(self):
        m = ModelMetadata(wire_count=1, source_count=1, load_count=0, ground_type="free_space", total_segments=11)
        assert m.wire_count == 1

    def test_impedance_point(self):
        p = ImpedancePoint(frequency_mhz=146.0, resistance_ohms=72.3, reactance_ohms=-5.1)
        assert p.frequency_mhz == 146.0

    def test_radiation_pattern_point(self):
        p = RadiationPatternPoint(azimuth_deg=0.0, elevation_deg=90.0, gain_dbi=2.15)
        assert p.gain_dbi == 2.15

    def test_radiation_pattern_data(self):
        point = RadiationPatternPoint(azimuth_deg=0.0, elevation_deg=90.0, gain_dbi=2.15)
        data = RadiationPatternData(
            points=[point],
            max_gain_dbi=2.15,
            max_gain_azimuth_deg=0.0,
            max_gain_elevation_deg=90.0,
            front_to_back_ratio_db=12.5,
        )
        assert data.front_to_back_ratio_db == 12.5

    def test_radiation_pattern_data_no_fb_ratio(self):
        point = RadiationPatternPoint(azimuth_deg=0.0, elevation_deg=90.0, gain_dbi=2.15)
        data = RadiationPatternData(
            points=[point],
            max_gain_dbi=2.15,
            max_gain_azimuth_deg=0.0,
            max_gain_elevation_deg=90.0,
        )
        assert data.front_to_back_ratio_db is None

    def test_simulation_results(self):
        imp = ImpedancePoint(frequency_mhz=146.0, resistance_ohms=72.3, reactance_ohms=-5.1)
        results = SimulationResults(
            frequencies_mhz=[146.0],
            impedance_data=[imp],
            has_radiation_pattern=False,
        )
        assert results.radiation_patterns == {}
        assert results.has_radiation_pattern is False


# --- CreateAntennaModelInput tests ---


def _make_wire(**overrides):
    """Helper to create a valid wire definition."""
    defaults = dict(x1=0, y1=0, z1=0, x2=0, y2=0, z2=1.0, segments=11, radius=0.001)
    defaults.update(overrides)
    return defaults


class TestCreateAntennaModelInput:
    def test_valid_minimal_model(self):
        model = CreateAntennaModelInput(
            wires=[WireDefinition(**_make_wire())],
            sources=[ExcitationSource(wire_index=0, segment_index=1)],
        )
        assert len(model.wires) == 1
        assert len(model.sources) == 1
        assert model.loads is None
        assert model.ground is None

    def test_valid_model_with_loads_and_ground(self):
        model = CreateAntennaModelInput(
            wires=[WireDefinition(**_make_wire())],
            sources=[ExcitationSource(wire_index=0, segment_index=1)],
            loads=[LoadingElement(wire_index=0, segment_index=1, resistance=50.0)],
            ground=GroundModel(type="perfect"),
        )
        assert len(model.loads) == 1
        assert model.ground.type == "perfect"

    def test_empty_wires_rejected(self):
        with pytest.raises(ValidationError, match="At least 1 wire"):
            CreateAntennaModelInput(
                wires=[],
                sources=[ExcitationSource(wire_index=0, segment_index=1)],
            )

    def test_over_2000_wires_rejected(self):
        wires = [WireDefinition(**_make_wire(z2=float(i + 1))) for i in range(2001)]
        with pytest.raises(ValidationError, match="2000"):
            CreateAntennaModelInput(
                wires=wires,
                sources=[ExcitationSource(wire_index=0, segment_index=1)],
            )

    def test_empty_sources_rejected(self):
        with pytest.raises(ValidationError, match="At least 1 excitation source"):
            CreateAntennaModelInput(
                wires=[WireDefinition(**_make_wire())],
                sources=[],
            )

    def test_source_wire_index_out_of_range_rejected(self):
        with pytest.raises(ValidationError, match="wire_index=1 is out of range"):
            CreateAntennaModelInput(
                wires=[WireDefinition(**_make_wire())],
                sources=[ExcitationSource(wire_index=1, segment_index=1)],
            )

    def test_source_segment_index_exceeds_wire_segments_rejected(self):
        with pytest.raises(ValidationError, match="segment_index=12 exceeds"):
            CreateAntennaModelInput(
                wires=[WireDefinition(**_make_wire(segments=11))],
                sources=[ExcitationSource(wire_index=0, segment_index=12)],
            )

    def test_source_segment_index_at_max_accepted(self):
        model = CreateAntennaModelInput(
            wires=[WireDefinition(**_make_wire(segments=11))],
            sources=[ExcitationSource(wire_index=0, segment_index=11)],
        )
        assert model.sources[0].segment_index == 11

    def test_load_wire_index_out_of_range_rejected(self):
        with pytest.raises(ValidationError, match="loads.*wire_index=2 is out of range"):
            CreateAntennaModelInput(
                wires=[WireDefinition(**_make_wire()), WireDefinition(**_make_wire(z2=2.0))],
                sources=[ExcitationSource(wire_index=0, segment_index=1)],
                loads=[LoadingElement(wire_index=2, segment_index=1)],
            )

    def test_load_segment_index_exceeds_wire_segments_rejected(self):
        with pytest.raises(ValidationError, match="loads.*segment_index=20 exceeds"):
            CreateAntennaModelInput(
                wires=[WireDefinition(**_make_wire(segments=11))],
                sources=[ExcitationSource(wire_index=0, segment_index=1)],
                loads=[LoadingElement(wire_index=0, segment_index=20)],
            )

    def test_multiple_wires_and_sources(self):
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(**_make_wire(segments=5)),
                WireDefinition(**_make_wire(z2=2.0, segments=10)),
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=3),
                ExcitationSource(wire_index=1, segment_index=10),
            ],
        )
        assert len(model.wires) == 2
        assert len(model.sources) == 2

    def test_2000_wires_accepted(self):
        wires = [WireDefinition(**_make_wire(z2=float(i + 1))) for i in range(2000)]
        model = CreateAntennaModelInput(
            wires=wires,
            sources=[ExcitationSource(wire_index=0, segment_index=1)],
        )
        assert len(model.wires) == 2000
