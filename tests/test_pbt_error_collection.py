# Feature: nec-file-load-save, Property 7: NEC Parser Collects All Validation Errors
"""Property-based test: NEC parser collects ALL validation errors rather than stopping at first.

For any NEC card deck containing multiple invalid cards (GW cards with zero-length
wires or invalid segments, EX cards referencing non-existent tags, LD cards with
non-finite values), the parser SHALL report ALL validation errors in a single error
response rather than stopping at the first error encountered.

Validates: Requirements 4.8, 4.9, 4.10, 4.11
"""

import pytest
import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.nec_parser import NecParseError, parse_nec_deck


# =============================================================================
# Strategies
# =============================================================================


@st.composite
def deck_with_n_errors(draw):
    """Generate a NEC deck with N independent errors.

    Each error is independently detectable — it does not depend on other
    errors being fixed first. We always include one valid GW card (tag 1,
    11 segments) so that EX cross-reference errors can fire independently.

    Error types:
    - gw_segments_0: GW card with segments=0 (must be 1-2000)
    - gw_neg_radius: GW card with negative radius (must be positive)
    - gw_zero_length: GW card where start == end (zero-length wire)
    - ex_bad_tag: EX card referencing non-existent tag 99
    - ex_bad_segment: EX card referencing segment 999 on tag 1 (exceeds 11)
    - ld_nan: LD card with NaN resistance value on tag 1
    """
    n_errors = draw(st.integers(min_value=2, max_value=5))

    # Start with a valid GW card (tag 1, 11 segments) so cross-reference
    # errors for EX/LD are independently detectable.
    lines = ["GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001"]

    # Generate N erroneous cards — each produces at least one error
    error_types = draw(
        st.lists(
            st.sampled_from([
                "gw_segments_0",
                "gw_neg_radius",
                "gw_zero_length",
                "ex_bad_tag",
                "ex_bad_segment",
                "ld_nan",
            ]),
            min_size=n_errors,
            max_size=n_errors,
        )
    )

    tag_counter = 2  # Start from 2 since tag 1 is used by valid wire
    for error_type in error_types:
        if error_type == "gw_segments_0":
            lines.append(f"GW,{tag_counter},0,0.0,0.0,-1.0,0.0,0.0,1.0,0.001")
            tag_counter += 1
        elif error_type == "gw_neg_radius":
            lines.append(f"GW,{tag_counter},11,0.0,0.0,-1.0,0.0,0.0,1.0,-0.001")
            tag_counter += 1
        elif error_type == "gw_zero_length":
            lines.append(f"GW,{tag_counter},11,0.0,0.0,0.0,0.0,0.0,0.0,0.001")
            tag_counter += 1
        elif error_type == "ex_bad_tag":
            # Tag 99 doesn't exist in our geometry
            lines.append("EX,0,99,6,0,1.0,0.0")
        elif error_type == "ex_bad_segment":
            # Segment 999 exceeds tag 1's 11 segments
            lines.append("EX,0,1,999,0,1.0,0.0")
        elif error_type == "ld_nan":
            # NaN in resistance field — non-finite value
            lines.append("LD,4,1,6,6,NaN,0.0,0.0")

    # Add a valid EX card so we don't get "missing excitation" errors
    # unless one of the error types already provides a valid EX on tag 1
    has_valid_ex = any(
        "EX" in l and "99" not in l and "999" not in l
        for l in lines
    )
    if not has_valid_ex:
        lines.append("EX,0,1,6,0,1.0,0.0")

    lines.append("GE,0")
    lines.append("EN")

    return "\n".join(lines), n_errors


# =============================================================================
# Property Test
# =============================================================================


@settings(max_examples=100)
@given(data=st.data())
def test_parser_collects_all_errors(data):
    """Property: NecParseError.errors contains at least N messages.

    When a NEC deck contains N independent errors, the parser must collect
    and report at least N error messages rather than stopping at the first.

    **Validates: Requirements 4.8, 4.9, 4.10, 4.11**
    """
    deck, n_expected_errors = data.draw(deck_with_n_errors())

    with pytest.raises(NecParseError) as exc_info:
        parse_nec_deck(deck)

    assert len(exc_info.value.errors) >= n_expected_errors, (
        f"Expected at least {n_expected_errors} errors but got "
        f"{len(exc_info.value.errors)}: {exc_info.value.errors}"
    )
