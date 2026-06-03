# Feature: nec-file-load-save, Property 5: NEC Formatter Structural Validity
"""Property-based test: format_nec_deck produces structurally valid NEC2 card decks.

Verifies card ordering, scientific notation formatting, integer field formatting,
line length constraints, and EN termination.

Validates: Requirements 5.1, 5.2, 5.3, 5.4, 7.1, 7.2, 7.3, 7.4, 7.7, 7.8
"""

import math
import re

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


# =============================================================================
# Hypothesis Strategies (reused from test_pbt_nec_roundtrip.py)
# =============================================================================


def _round_to_e10_5(value: float) -> float:
    """Round a float to its E10.5 representation."""
    if value == 0.0 or abs(value) < 1e-99:
        return 0.0
    return float(f"{value:.5E}")


@st.composite
def valid_wire(draw):
    """Generate a valid WireDefinition with non-zero length.

    Coordinate range limited to ±100 and radius to 1e-6..0.1 to ensure
    E10.5 format preserves values within tolerance.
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
    assume(radius > 0)
    return WireDefinition(
        x1=x1, y1=y1, z1=z1, x2=x2, y2=y2, z2=z2, segments=segments, radius=radius
    )


@st.composite
def valid_model_input(draw):
    """Generate a valid CreateAntennaModelInput with NEC-friendly ranges."""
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
def test_nec_formatter_structural_validity(data):
    """Property 5: NEC formatter produces structurally valid card decks.

    Verifies:
    1. Card order: CM/CE < GW < GE < GN < LD < EX < FR < RP < EN
    2. Scientific notation: float fields use >=5 decimal places
    3. Integer fields: no decimal points in tag/segment fields
    4. GW lines <= 96 chars (fixed 12-char E fields), non-GW lines <= 80 chars
    5. EN is last non-empty line
    """
    model_input = data.draw(valid_model_input())
    deck = format_nec_deck(model_input)
    lines = [line for line in deck.split("\n") if line.strip()]

    # 1. Card order — cards must appear in standard NEC2 order
    CARD_ORDER = {
        "CM": 0,
        "CE": 1,
        "GW": 2,
        "GE": 3,
        "GN": 4,
        "LD": 5,
        "EX": 6,
        "FR": 7,
        "RP": 8,
        "EN": 9,
    }
    last_order = -1
    for line in lines:
        card_type = line[:2]
        if card_type in CARD_ORDER:
            order = CARD_ORDER[card_type]
            assert order >= last_order, (
                f"Card {card_type} (order {order}) appeared after card with order {last_order}"
            )
            last_order = order

    # 2. GW lines have scientific notation with >= 5 decimal places
    sci_pattern = re.compile(r"[+-]?\d\.\d{5,}E[+-]\d{2}")
    for line in lines:
        if line.startswith("GW"):
            floats_found = sci_pattern.findall(line)
            assert len(floats_found) == 7, (
                f"GW line should have 7 float fields in scientific notation, "
                f"got {len(floats_found)}: {line}"
            )

    # 3. Integer fields in GW/EX/LD/GE/GN don't have decimal points
    for line in lines:
        if line.startswith("GW"):
            # GW: cols 2-7 = tag (I5), cols 7-12 = segments (I5)
            tag_field = line[2:7]
            seg_field = line[7:12]
            assert "." not in tag_field, f"GW tag field has decimal: '{tag_field}'"
            assert "." not in seg_field, f"GW seg field has decimal: '{seg_field}'"
        elif line.startswith("EX"):
            # EX: cols 2-7 = type (I5), 7-12 = tag (I5), 12-17 = seg (I5), 17-22 = reserved (I5)
            for i in range(4):
                field = line[2 + i * 5 : 7 + i * 5]
                assert "." not in field, (
                    f"EX integer field {i} has decimal: '{field}'"
                )
        elif line.startswith("LD"):
            # LD: cols 2-7 = type, 7-12 = tag, 12-17 = seg start, 17-22 = seg end
            for i in range(4):
                field = line[2 + i * 5 : 7 + i * 5]
                assert "." not in field, (
                    f"LD integer field {i} has decimal: '{field}'"
                )
        elif line.startswith("GE"):
            # GE: cols 2-7 = ground flag (I5)
            field = line[2:7]
            assert "." not in field, f"GE flag field has decimal: '{field}'"
        elif line.startswith("GN"):
            # GN: multiple I5 fields before any floats
            # GN type at 2-7, then up to 3 more I5 fields (7-12, 12-17, 17-22)
            for i in range(min(4, (len(line) - 2) // 5)):
                field = line[2 + i * 5 : 7 + i * 5]
                # Stop checking if we hit a float field (contains E)
                if "E" in field or "e" in field:
                    break
                assert "." not in field, (
                    f"GN integer field {i} has decimal: '{field}'"
                )

    # 4. Line length: GW lines <= 96 chars; non-GW lines <= 80 chars
    for line in lines:
        if line.startswith("GW"):
            assert len(line) <= 96, (
                f"GW line exceeds 96 chars ({len(line)} chars): "
                f"{line[:50]}..."
            )
        else:
            assert len(line) <= 80, (
                f"Non-GW line exceeds 80 chars ({len(line)} chars): "
                f"{line[:40]}..."
            )

    # 5. EN is last non-empty line
    assert lines[-1].startswith("EN"), (
        f"Last line should start with 'EN', got: '{lines[-1][:10]}'"
    )
