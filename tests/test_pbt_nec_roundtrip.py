# Feature: nec-file-load-save, Property 2: NEC Format Round-Trip Fidelity
"""Property-based test: format_nec_deck → parse_nec_deck preserves model
within tolerances dictated by the E10.5 Fortran format.

Validates: Requirements 6.6, 6.7, 6.8, 6.9
"""

import math

import pytest
import hypothesis.strategies as st
from hypothesis import assume, given, settings

from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    GroundModel,
    LoadingElement,
    WireDefinition,
)
from nec2_mcp_server.nec_formatter import format_nec_deck
from nec2_mcp_server.nec_parser import parse_nec_deck


# =============================================================================
# Helper: round to E10.5 representation
# =============================================================================


def _round_to_e10_5(value: float) -> float:
    """Round a float to its E10.5 representation.

    E10.5 format gives 6 significant digits (1 before decimal + 5 after).
    Rounding the input to this precision ensures the format→parse round-trip
    is lossless within the specified tolerances.

    Values with magnitude < 1e-99 are clamped to 0.0 because E10.5 cannot
    represent exponents with more than 2 digits within the 10-char field width.
    """
    if value == 0.0 or abs(value) < 1e-99:
        return 0.0
    # Format and parse back to get the exact E10.5 representation
    return float(f"{value:.5E}")


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def valid_wire(draw):
    """Generate a valid WireDefinition with non-zero length.

    Coordinate range limited to ±100 and radius to 1e-6..0.1 to ensure
    E10.5 format (5 decimal places) preserves values within tolerance.
    All float values are pre-rounded to E10.5 representation to guarantee
    round-trip fidelity within the specified tolerances.
    """
    coords = [
        _round_to_e10_5(
            draw(
                st.floats(
                    min_value=-100.0,
                    max_value=100.0,
                    allow_nan=False,
                    allow_infinity=False,
                )
            )
        )
        for _ in range(6)
    ]
    x1, y1, z1, x2, y2, z2 = coords
    # Ensure non-zero length
    assume(math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2) > 1e-4)
    segments = draw(st.integers(min_value=1, max_value=2000))
    radius = _round_to_e10_5(
        draw(
            st.floats(
                min_value=1e-6, max_value=0.1, allow_nan=False, allow_infinity=False
            )
        )
    )
    # Ensure radius stays positive after rounding
    assume(radius > 0)
    return WireDefinition(
        x1=x1, y1=y1, z1=z1, x2=x2, y2=y2, z2=z2, segments=segments, radius=radius
    )


@st.composite
def valid_model_input(draw):
    """Generate a valid CreateAntennaModelInput with NEC-friendly ranges.

    Voltage values limited to ±100 and load RLC values to ranges where
    5 decimal places of scientific notation preserve the value within tolerance.
    All floats pre-rounded to E10.5 representation.
    """
    wires = draw(st.lists(valid_wire(), min_size=1, max_size=5))

    # Generate sources referencing valid wires
    sources = []
    for _ in range(draw(st.integers(1, 3))):
        wire_idx = draw(st.integers(0, len(wires) - 1))
        seg_idx = draw(st.integers(1, wires[wire_idx].segments))
        v_real = _round_to_e10_5(
            draw(st.floats(-100, 100, allow_nan=False, allow_infinity=False))
        )
        v_imag = _round_to_e10_5(
            draw(st.floats(-100, 100, allow_nan=False, allow_infinity=False))
        )
        sources.append(
            ExcitationSource(
                wire_index=wire_idx,
                segment_index=seg_idx,
                voltage_real=v_real,
                voltage_imag=v_imag,
            )
        )

    # Optional loads
    loads = None
    if draw(st.booleans()):
        loads = []
        for _ in range(draw(st.integers(1, 3))):
            wire_idx = draw(st.integers(0, len(wires) - 1))
            seg_idx = draw(st.integers(1, wires[wire_idx].segments))
            loads.append(
                LoadingElement(
                    wire_index=wire_idx,
                    segment_index=seg_idx,
                    resistance=_round_to_e10_5(
                        draw(
                            st.floats(
                                -100, 100, allow_nan=False, allow_infinity=False
                            )
                        )
                    ),
                    inductance=_round_to_e10_5(
                        draw(
                            st.floats(
                                -0.1, 0.1, allow_nan=False, allow_infinity=False
                            )
                        )
                    ),
                    capacitance=_round_to_e10_5(
                        draw(
                            st.floats(
                                -1e-6, 1e-6, allow_nan=False, allow_infinity=False
                            )
                        )
                    ),
                )
            )

    # Optional ground
    ground = None
    if draw(st.booleans()):
        ground_type = draw(st.sampled_from(["free_space", "perfect", "real"]))
        if ground_type == "real":
            ground = GroundModel(
                type="real",
                conductivity=_round_to_e10_5(
                    draw(
                        st.floats(
                            1e-6, 1.0, allow_nan=False, allow_infinity=False
                        )
                    )
                ),
                dielectric_constant=_round_to_e10_5(
                    draw(
                        st.floats(
                            1.0, 100.0, allow_nan=False, allow_infinity=False
                        )
                    )
                ),
            )
        else:
            ground = GroundModel(type=ground_type)

    return CreateAntennaModelInput(
        wires=wires, sources=sources, loads=loads, ground=ground
    )


# =============================================================================
# Property Test
# =============================================================================


@settings(max_examples=100)
@given(data=st.data())
def test_nec_round_trip_preserves_model(data):
    """Property 2: format_nec_deck → parse_nec_deck preserves model within tolerances."""
    model_input = data.draw(valid_model_input())

    # Format to NEC deck
    nec_deck = format_nec_deck(model_input)

    # Parse back
    parsed = parse_nec_deck(nec_deck)

    # --- Verify wire count and ordering preserved ---
    assert len(parsed.wires) == len(model_input.wires)
    for orig, rt in zip(model_input.wires, parsed.wires):
        # Coordinates within ±1e-6 meters
        assert rt.x1 == pytest.approx(orig.x1, abs=1e-6)
        assert rt.y1 == pytest.approx(orig.y1, abs=1e-6)
        assert rt.z1 == pytest.approx(orig.z1, abs=1e-6)
        assert rt.x2 == pytest.approx(orig.x2, abs=1e-6)
        assert rt.y2 == pytest.approx(orig.y2, abs=1e-6)
        assert rt.z2 == pytest.approx(orig.z2, abs=1e-6)
        # Segments exactly equal
        assert rt.segments == orig.segments
        # Radii within ±1e-9 meters
        assert rt.radius == pytest.approx(orig.radius, abs=1e-9)

    # --- Verify sources ---
    assert len(parsed.sources) == len(model_input.sources)
    for orig, rt in zip(model_input.sources, parsed.sources):
        # Wire index and segment index exactly equal
        assert rt.wire_index == orig.wire_index
        assert rt.segment_index == orig.segment_index
        # Voltage values within ±1e-6
        assert rt.voltage_real == pytest.approx(orig.voltage_real, abs=1e-6)
        assert rt.voltage_imag == pytest.approx(orig.voltage_imag, abs=1e-6)

    # --- Verify loads ---
    if model_input.loads is None or len(model_input.loads) == 0:
        assert len(parsed.loads) == 0
    else:
        assert len(parsed.loads) == len(model_input.loads)
        for orig, rt in zip(model_input.loads, parsed.loads):
            # Wire index and segment index exactly equal
            assert rt.wire_index == orig.wire_index
            assert rt.segment_index == orig.segment_index
            # Load parameters within ±1e-9
            assert rt.resistance == pytest.approx(orig.resistance, abs=1e-9)
            assert rt.inductance == pytest.approx(orig.inductance, abs=1e-9)
            assert rt.capacitance == pytest.approx(orig.capacitance, abs=1e-9)

    # --- Verify ground ---
    if model_input.ground is None:
        # No ground config means no GN card, parser returns None
        assert parsed.ground is None
    elif model_input.ground.type == "free_space":
        # free_space is now emitted as GN 0 and parsed back as free_space
        assert parsed.ground is not None
        assert parsed.ground.type == "free_space"
    else:
        assert parsed.ground is not None
        # Ground type exactly equal
        assert parsed.ground.type == model_input.ground.type
        if model_input.ground.type == "real":
            # Ground parameters within ±1e-9
            assert parsed.ground.conductivity == pytest.approx(
                model_input.ground.conductivity, abs=1e-9
            )
            assert parsed.ground.dielectric_constant == pytest.approx(
                model_input.ground.dielectric_constant, abs=1e-9
            )
