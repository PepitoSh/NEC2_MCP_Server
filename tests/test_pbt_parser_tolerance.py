# Feature: nec-file-load-save, Property 6: NEC Parser Tolerates Format Variations
"""Property-based test: parser produces equivalent model regardless of format variations.

The parser SHALL successfully parse any valid NEC card deck regardless of:
- Delimiter choice (commas, spaces, tabs, or mixed)
- Card type case (uppercase, lowercase, mixed)
- Leading/trailing whitespace on lines
- Blank lines interspersed between cards
- Presence of EN/FR/RP cards (which are ignored)

Validates: Requirements 5.5, 5.7, 5.8, 5.9, 7.9, 7.10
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
from nec2_mcp_server.nec_parser import parse_nec_deck


# =============================================================================
# Helper: round to E10.5 representation (same as roundtrip test)
# =============================================================================


def _round_to_e10_5(value: float) -> float:
    """Round a float to its E10.5 representation."""
    if value == 0.0 or abs(value) < 1e-99:
        return 0.0
    return float(f"{value:.5E}")


# =============================================================================
# Hypothesis Strategies (model generation, reused from roundtrip test)
# =============================================================================


@st.composite
def valid_wire(draw):
    """Generate a valid WireDefinition with non-zero length.

    Values pre-rounded to E10.5 for tolerance comparison.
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
    assume(math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2) > 1e-4)
    segments = draw(st.integers(min_value=1, max_value=2000))
    radius = _round_to_e10_5(
        draw(
            st.floats(
                min_value=1e-6, max_value=0.1, allow_nan=False, allow_infinity=False
            )
        )
    )
    assume(radius > 0)
    return WireDefinition(
        x1=x1, y1=y1, z1=z1, x2=x2, y2=y2, z2=z2, segments=segments, radius=radius
    )


@st.composite
def valid_model_input(draw):
    """Generate a valid CreateAntennaModelInput with NEC-friendly ranges."""
    wires = draw(st.lists(valid_wire(), min_size=1, max_size=5))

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
                        draw(st.floats(-100, 100, allow_nan=False, allow_infinity=False))
                    ),
                    inductance=_round_to_e10_5(
                        draw(st.floats(-0.1, 0.1, allow_nan=False, allow_infinity=False))
                    ),
                    capacitance=_round_to_e10_5(
                        draw(st.floats(-1e-6, 1e-6, allow_nan=False, allow_infinity=False))
                    ),
                )
            )

    ground = None
    if draw(st.booleans()):
        ground_type = draw(st.sampled_from(["free_space", "perfect", "real"]))
        if ground_type == "real":
            ground = GroundModel(
                type="real",
                conductivity=_round_to_e10_5(
                    draw(st.floats(1e-6, 1.0, allow_nan=False, allow_infinity=False))
                ),
                dielectric_constant=_round_to_e10_5(
                    draw(st.floats(1.0, 100.0, allow_nan=False, allow_infinity=False))
                ),
            )
        else:
            ground = GroundModel(type=ground_type)

    return CreateAntennaModelInput(
        wires=wires, sources=sources, loads=loads, ground=ground
    )


# =============================================================================
# Strategy: Generate free-format NEC deck with random format variations
# =============================================================================


@st.composite
def deck_with_variations(draw, model_input: CreateAntennaModelInput):
    """Generate a free-format NEC deck from model_input with random formatting.

    Applies random variations:
    - Delimiter choice (comma, space, tab, multiple spaces)
    - Card type case (upper, lower, mixed)
    - Leading/trailing whitespace
    - Blank lines between cards
    - EN/FR/RP cards inserted at random positions
    """
    lines = []

    # --- GW cards ---
    for i, wire in enumerate(model_input.wires):
        tag = i + 1
        card = draw(st.sampled_from(["GW", "gw", "Gw", "gW"]))
        delim = draw(st.sampled_from([",", " ", "\t", "  ", ", "]))
        fields = [
            str(tag),
            str(wire.segments),
            f"{wire.x1:.5E}",
            f"{wire.y1:.5E}",
            f"{wire.z1:.5E}",
            f"{wire.x2:.5E}",
            f"{wire.y2:.5E}",
            f"{wire.z2:.5E}",
            f"{wire.radius:.5E}",
        ]
        leading = draw(st.sampled_from(["", " ", "  ", "\t"]))
        trailing = draw(st.sampled_from(["", " ", "  "]))
        lines.append(leading + card + delim + delim.join(fields) + trailing)

        # Randomly insert blank lines
        if draw(st.booleans()):
            lines.append("")

    # --- GE card ---
    ground_flag = "1" if (model_input.ground and model_input.ground.type != "free_space") else "0"
    ge_card = draw(st.sampled_from(["GE", "ge", "Ge", "gE"]))
    ge_delim = draw(st.sampled_from([",", " ", "\t", "  "]))
    lines.append(ge_card + ge_delim + ground_flag)

    if draw(st.booleans()):
        lines.append("")

    # --- GN card (if ground is not free_space) ---
    if model_input.ground and model_input.ground.type != "free_space":
        gn_card = draw(st.sampled_from(["GN", "gn", "Gn", "gN"]))
        gn_delim = draw(st.sampled_from([",", " ", "\t", "  "]))

        if model_input.ground.type == "perfect":
            gn_fields = ["1", "0", "0", "0"]
        else:
            # Real ground: type 2, radials=0, reserved=0, reserved=0, dielectric, conductivity
            gn_fields = [
                "2",
                "0",
                "0",
                "0",
                f"{model_input.ground.dielectric_constant:.5E}",
                f"{model_input.ground.conductivity:.5E}",
            ]

        leading = draw(st.sampled_from(["", " ", "  "]))
        lines.append(leading + gn_card + gn_delim + gn_delim.join(gn_fields))

        if draw(st.booleans()):
            lines.append("")

    # --- LD cards ---
    if model_input.loads:
        for load in model_input.loads:
            ld_card = draw(st.sampled_from(["LD", "ld", "Ld", "lD"]))
            ld_delim = draw(st.sampled_from([",", " ", "\t", "  ", ", "]))
            wire_tag = load.wire_index + 1  # Convert 0-based to 1-based tag
            ld_fields = [
                "4",  # RLC series type
                str(wire_tag),
                str(load.segment_index),
                str(load.segment_index),  # seg_end = seg_start
                f"{load.resistance:.5E}",
                f"{load.inductance:.5E}",
                f"{load.capacitance:.5E}",
            ]
            leading = draw(st.sampled_from(["", " ", "\t"]))
            trailing = draw(st.sampled_from(["", " "]))
            lines.append(leading + ld_card + ld_delim + ld_delim.join(ld_fields) + trailing)

            if draw(st.booleans()):
                lines.append("")

    # --- EX cards ---
    for source in model_input.sources:
        ex_card = draw(st.sampled_from(["EX", "ex", "Ex", "eX"]))
        ex_delim = draw(st.sampled_from([",", " ", "\t", "  ", ", "]))
        wire_tag = source.wire_index + 1  # Convert 0-based to 1-based tag
        ex_fields = [
            "0",  # Voltage source type
            str(wire_tag),
            str(source.segment_index),
            "0",  # Reserved
            f"{source.voltage_real:.5E}",
            f"{source.voltage_imag:.5E}",
        ]
        leading = draw(st.sampled_from(["", " ", "  "]))
        trailing = draw(st.sampled_from(["", " ", "  "]))
        lines.append(leading + ex_card + ex_delim + ex_delim.join(ex_fields) + trailing)

        if draw(st.booleans()):
            lines.append("")

    # --- Insert ignored cards (FR, RP) at random positions ---
    if draw(st.booleans()):
        fr_card = draw(st.sampled_from(["FR", "fr", "Fr"]))
        fr_line = f"{fr_card} 0 1 0 0 1.46000E+02 0.00000E+00"
        pos = draw(st.integers(0, len(lines)))
        lines.insert(pos, fr_line)

    if draw(st.booleans()):
        rp_card = draw(st.sampled_from(["RP", "rp", "Rp"]))
        rp_line = f"{rp_card} 0 37 73 1000"
        pos = draw(st.integers(0, len(lines)))
        lines.insert(pos, rp_line)

    # --- EN card at end ---
    en_card = draw(st.sampled_from(["EN", "en", "En", "eN"]))
    lines.append(en_card)

    return "\n".join(lines)


# =============================================================================
# Property Test
# =============================================================================


@settings(max_examples=100)
@given(data=st.data())
def test_parser_tolerates_format_variations(data):
    """Property 6: Parser produces equivalent model regardless of format variations.

    For any valid NEC card deck, the parser SHALL successfully parse the model
    regardless of delimiter choice, card type case, leading/trailing whitespace,
    blank lines, and presence of EN/FR/RP cards.
    """
    model_input = data.draw(valid_model_input())

    # Generate a free-format deck with random variations
    varied_deck = data.draw(deck_with_variations(model_input))

    # Parse the varied deck — should not raise
    parsed = parse_nec_deck(varied_deck)

    # --- Verify wire count and ordering preserved ---
    assert len(parsed.wires) == len(model_input.wires)
    for orig, rt in zip(model_input.wires, parsed.wires):
        assert rt.x1 == pytest.approx(orig.x1, abs=1e-6)
        assert rt.y1 == pytest.approx(orig.y1, abs=1e-6)
        assert rt.z1 == pytest.approx(orig.z1, abs=1e-6)
        assert rt.x2 == pytest.approx(orig.x2, abs=1e-6)
        assert rt.y2 == pytest.approx(orig.y2, abs=1e-6)
        assert rt.z2 == pytest.approx(orig.z2, abs=1e-6)
        assert rt.segments == orig.segments
        assert rt.radius == pytest.approx(orig.radius, abs=1e-9)

    # --- Verify sources ---
    assert len(parsed.sources) == len(model_input.sources)
    for orig, rt in zip(model_input.sources, parsed.sources):
        assert rt.wire_index == orig.wire_index
        assert rt.segment_index == orig.segment_index
        assert rt.voltage_real == pytest.approx(orig.voltage_real, abs=1e-6)
        assert rt.voltage_imag == pytest.approx(orig.voltage_imag, abs=1e-6)

    # --- Verify loads ---
    if model_input.loads is None or len(model_input.loads) == 0:
        assert len(parsed.loads) == 0
    else:
        assert len(parsed.loads) == len(model_input.loads)
        for orig, rt in zip(model_input.loads, parsed.loads):
            assert rt.wire_index == orig.wire_index
            assert rt.segment_index == orig.segment_index
            assert rt.resistance == pytest.approx(orig.resistance, abs=1e-9)
            assert rt.inductance == pytest.approx(orig.inductance, abs=1e-9)
            assert rt.capacitance == pytest.approx(orig.capacitance, abs=1e-9)

    # --- Verify ground ---
    if model_input.ground is None or model_input.ground.type == "free_space":
        # free_space is not emitted as GN card, so parsed ground should be None
        assert parsed.ground is None
    else:
        assert parsed.ground is not None
        assert parsed.ground.type == model_input.ground.type
        if model_input.ground.type == "real":
            assert parsed.ground.conductivity == pytest.approx(
                model_input.ground.conductivity, abs=1e-9
            )
            assert parsed.ground.dielectric_constant == pytest.approx(
                model_input.ground.dielectric_constant, abs=1e-9
            )
