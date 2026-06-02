"""Unit tests for nec_parser module.

Tests cover: simple dipole parse, comma-delimited, mixed-case, blank lines,
EN/FR/RP ignored, CM/CE comments, multiple errors collected, missing geometry,
missing excitation, invalid GW values, bad EX references, EX segment out of range,
non-finite LD values, duplicate tag rejection, and ground parsing.
"""

import pytest

from nec2_mcp_server.nec_parser import NecParseError, ParsedNecModel, parse_nec_deck


class TestSimpleDipoleParse:
    """Test parsing a standard fixed-format NEC deck with one GW and one EX card."""

    def test_parses_single_wire_and_source(self):
        deck = (
            "GW  1   11  0.00000  0.00000 -0.50000  0.00000  0.00000  0.50000  0.00100\n"
            "GE  0\n"
            "EX  0  1  6  0  1.0  0.0\n"
            "EN\n"
        )
        result = parse_nec_deck(deck)

        assert isinstance(result, ParsedNecModel)
        assert len(result.wires) == 1
        assert len(result.sources) == 1

        wire = result.wires[0]
        assert wire.x1 == 0.0
        assert wire.y1 == 0.0
        assert wire.z1 == pytest.approx(-0.5)
        assert wire.x2 == 0.0
        assert wire.y2 == 0.0
        assert wire.z2 == pytest.approx(0.5)
        assert wire.segments == 11
        assert wire.radius == pytest.approx(0.001)

        source = result.sources[0]
        assert source.wire_index == 0
        assert source.segment_index == 6
        assert source.voltage_real == pytest.approx(1.0)
        assert source.voltage_imag == pytest.approx(0.0)


class TestCommaDelimitedFormat:
    """Test parsing comma-delimited NEC card format."""

    def test_parses_comma_separated_fields(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        result = parse_nec_deck(deck)

        assert len(result.wires) == 1
        assert len(result.sources) == 1

        wire = result.wires[0]
        assert wire.segments == 11
        assert wire.z1 == pytest.approx(-0.5)
        assert wire.z2 == pytest.approx(0.5)
        assert wire.radius == pytest.approx(0.001)

        source = result.sources[0]
        assert source.wire_index == 0
        assert source.segment_index == 6


class TestMixedCaseCardTypes:
    """Test parsing with mixed-case card type identifiers."""

    def test_parses_lowercase_and_mixed_case(self):
        deck = (
            "gw,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "Ge,0\n"
            "eX,0,1,6,0,1.0,0.0\n"
            "en\n"
        )
        result = parse_nec_deck(deck)

        assert len(result.wires) == 1
        assert len(result.sources) == 1

    def test_parses_all_upper_mixed(self):
        deck = (
            "Gw,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "gE,0\n"
            "Ex,0,1,6,0,1.0,0.0\n"
            "En\n"
        )
        result = parse_nec_deck(deck)

        assert len(result.wires) == 1
        assert len(result.sources) == 1


class TestBlankLines:
    """Test that blank lines are ignored during parsing."""

    def test_blank_lines_are_ignored(self):
        deck = (
            "\n"
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "\n"
            "\n"
            "GE,0\n"
            "\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "\n"
            "EN\n"
            "\n"
        )
        result = parse_nec_deck(deck)

        assert len(result.wires) == 1
        assert len(result.sources) == 1


class TestENFRRPIgnored:
    """Test that EN, FR, RP cards don't affect the parse result."""

    def test_control_cards_ignored(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "FR,0,1,0,0,146.0,0.0\n"
            "RP,0,37,73,1000,0.0,0.0,5.0,5.0\n"
            "EN\n"
        )
        result = parse_nec_deck(deck)

        assert len(result.wires) == 1
        assert len(result.sources) == 1
        # FR and RP should not affect the result
        assert result.loads == []
        assert result.ground is None


class TestCMCEComments:
    """Test that CM cards before CE are extracted as comments."""

    def test_comments_extracted(self):
        deck = (
            "CM Half-wave dipole for 146 MHz\n"
            "CM Designed for 2m band\n"
            "CE\n"
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        result = parse_nec_deck(deck)

        assert len(result.comments) == 2
        assert result.comments[0] == "Half-wave dipole for 146 MHz"
        assert result.comments[1] == "Designed for 2m band"

    def test_no_comments_yields_empty_list(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        result = parse_nec_deck(deck)
        assert result.comments == []


class TestMultipleErrorsCollected:
    """Test that NecParseError collects multiple errors from a bad deck."""

    def test_multiple_bad_gw_cards_report_all_errors(self):
        deck = (
            "GW,1,0,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"  # segments=0 (invalid)
            "GW,2,11,0.0,0.0,-0.5,0.0,0.0,0.5,-0.001\n"  # radius negative (invalid)
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        # Should have at least 2 errors (one for each bad GW card)
        assert len(exc_info.value.errors) >= 2

    def test_error_messages_contain_details(self):
        deck = (
            "GW,1,0,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"  # segments=0
            "GW,2,11,0.0,0.0,-0.5,0.0,0.0,0.5,-0.001\n"  # radius=-0.001
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        errors_text = " ".join(exc_info.value.errors)
        assert "segments" in errors_text.lower() or "segment" in errors_text.lower()
        assert "radius" in errors_text.lower()


class TestMissingGeometry:
    """Test that a deck with no GW cards raises proper error."""

    def test_no_gw_cards_raises_error(self):
        deck = (
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        assert any(
            "No valid antenna geometry found" in err
            for err in exc_info.value.errors
        )


class TestMissingExcitation:
    """Test that a deck with GW but no EX cards raises proper error."""

    def test_no_ex_cards_raises_error(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        assert any(
            "At least one excitation source is required" in err
            for err in exc_info.value.errors
        )


class TestInvalidGWValues:
    """Test various invalid GW field values produce appropriate errors."""

    def test_non_numeric_field(self):
        deck = (
            "GW,1,11,abc,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        errors_text = " ".join(exc_info.value.errors)
        assert "not a valid number" in errors_text or "No valid antenna geometry" in errors_text

    def test_zero_length_wire(self):
        deck = (
            "GW,1,11,0.0,0.0,0.0,0.0,0.0,0.0,0.001\n"  # start == end
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        errors_text = " ".join(exc_info.value.errors)
        assert "zero length" in errors_text.lower()

    def test_non_positive_radius(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.0\n"  # radius=0
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        errors_text = " ".join(exc_info.value.errors)
        assert "radius" in errors_text.lower()

    def test_segments_zero(self):
        deck = (
            "GW,1,0,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"  # segments=0
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        errors_text = " ".join(exc_info.value.errors)
        assert "segment" in errors_text.lower()


class TestBadEXReferences:
    """Test that EX referencing a non-existent tag produces appropriate error."""

    def test_unknown_tag_reference(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EX,0,99,6,0,1.0,0.0\n"  # tag 99 doesn't exist
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        assert any(
            "EX card references unknown wire tag 99" in err
            for err in exc_info.value.errors
        )


class TestEXSegmentOutOfRange:
    """Test that EX segment exceeding wire segments produces error."""

    def test_segment_exceeds_wire_segments(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EX,0,1,20,0,1.0,0.0\n"  # segment 20 > 11 segments
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        errors_text = " ".join(exc_info.value.errors)
        assert "segment" in errors_text.lower()
        assert "exceeds" in errors_text.lower() or "20" in errors_text


class TestNonFiniteLDValues:
    """Test that LD cards with NaN or Inf values produce errors."""

    def test_nan_resistance(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "LD,4,1,6,6,NaN,0.0,0.0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        errors_text = " ".join(exc_info.value.errors)
        assert "finite" in errors_text.lower() or "nan" in errors_text.lower()

    def test_inf_resistance(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "LD,4,1,6,6,Inf,0.0,0.0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        errors_text = " ".join(exc_info.value.errors)
        assert "finite" in errors_text.lower() or "inf" in errors_text.lower()


class TestDuplicateTagRejection:
    """Test that duplicate GW tags produce an error."""

    def test_duplicate_tag_error(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GW,1,11,1.0,0.0,-0.5,1.0,0.0,0.5,0.001\n"  # duplicate tag 1
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        with pytest.raises(NecParseError) as exc_info:
            parse_nec_deck(deck)

        assert any(
            "Duplicate wire tag 1 found" in err
            for err in exc_info.value.errors
        )


class TestGroundParsing:
    """Test parsing GN cards with different ground types."""

    def test_perfect_ground(self):
        deck = (
            "GW,1,11,0.0,0.0,0.0,0.0,0.0,0.5,0.001\n"
            "GE,1\n"
            "GN,1,0,0,0,0.0,0.0\n"
            "EX,0,1,1,0,1.0,0.0\n"
            "EN\n"
        )
        result = parse_nec_deck(deck)

        assert result.ground is not None
        assert result.ground.type == "perfect"

    def test_real_ground(self):
        deck = (
            "GW,1,11,0.0,0.0,0.0,0.0,0.0,0.5,0.001\n"
            "GE,1\n"
            "GN,2,0,0,0,13.0,0.005\n"
            "EX,0,1,1,0,1.0,0.0\n"
            "EN\n"
        )
        result = parse_nec_deck(deck)

        assert result.ground is not None
        assert result.ground.type == "real"
        assert result.ground.dielectric_constant == pytest.approx(13.0)
        assert result.ground.conductivity == pytest.approx(0.005)

    def test_no_ground_card_yields_none(self):
        deck = (
            "GW,1,11,0.0,0.0,-0.5,0.0,0.0,0.5,0.001\n"
            "GE,0\n"
            "EX,0,1,6,0,1.0,0.0\n"
            "EN\n"
        )
        result = parse_nec_deck(deck)
        assert result.ground is None
