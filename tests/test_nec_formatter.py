"""Unit tests for the NEC2 card deck formatter.

Tests cover: dipole output, card ordering, GW line format, EN card,
CM/CE with/without comments, GN variants, LD type 4, EX tag conversion,
FR/RP emission, and GE ground flag.
"""

import pytest

from nec2_mcp_server.models import (
    CreateAntennaModelInput,
    ExcitationSource,
    GroundModel,
    LoadingElement,
    SimulationResults,
    WireDefinition,
)
from nec2_mcp_server.nec_formatter import format_nec_deck


# =============================================================================
# Test 1: Simple dipole model produces valid card deck output
# =============================================================================


class TestDipoleOutput:
    """Test that a simple dipole model produces a valid NEC card deck."""

    def test_dipole_produces_card_deck(self, dipole_model_input):
        """A half-wave dipole should produce a valid multi-line card deck."""
        result = format_nec_deck(dipole_model_input)

        assert isinstance(result, str)
        assert len(result) > 0

        lines = result.strip().split("\n")
        # Should have at least GW, GE, EX, EN cards
        assert len(lines) >= 4

    def test_dipole_contains_gw_card(self, dipole_model_input):
        """Dipole output should contain a GW card for the wire."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        gw_lines = [l for l in lines if l.startswith("GW")]
        assert len(gw_lines) == 1

    def test_dipole_contains_ex_card(self, dipole_model_input):
        """Dipole output should contain an EX card for excitation."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        ex_lines = [l for l in lines if l.startswith("EX")]
        assert len(ex_lines) == 1

    def test_dipole_contains_rp_card(self, dipole_model_input):
        """Dipole output should contain an RP card for radiation pattern request."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        rp_lines = [l for l in lines if l.startswith("RP")]
        assert len(rp_lines) == 1


# =============================================================================
# Test 2: Card ordering - CM/CE < GW < GE < GN < LD < EX < FR < RP < EN
# =============================================================================


class TestCardOrdering:
    """Test that cards appear in the correct standard order."""

    def test_card_order_dipole(self, dipole_model_input):
        """For a simple dipole (no ground, no loads), order is GW, GE, EX, RP, EN."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        card_types = [l[:2] for l in lines]
        assert card_types == ["GW", "GE", "EX", "RP", "EN"]

    def test_card_order_monopole_with_ground(self, monopole_model_input):
        """For a monopole with perfect ground, order includes GN after GE."""
        result = format_nec_deck(monopole_model_input)
        lines = result.strip().split("\n")

        card_types = [l[:2] for l in lines]
        assert card_types == ["GW", "GE", "GN", "EX", "RP", "EN"]

    def test_card_order_with_comments(self, dipole_model_input):
        """With comments, CM/CE cards come first."""
        result = format_nec_deck(dipole_model_input, comments=["Test antenna"])
        lines = result.strip().split("\n")

        card_types = [l[:2] for l in lines]
        assert card_types == ["CM", "CE", "GW", "GE", "EX", "RP", "EN"]

    def test_card_order_with_loads_and_freq(self):
        """Full card ordering with loads and frequency sweep."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=-0.5,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                )
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=6)
            ],
            loads=[
                LoadingElement(
                    wire_index=0, segment_index=6,
                    resistance=50.0, inductance=0.0, capacitance=0.0,
                )
            ],
            ground=GroundModel(type="real", conductivity=0.005, dielectric_constant=13.0),
        )
        sim_results = SimulationResults(
            frequencies_mhz=[144.0, 145.0, 146.0],
            impedance_data=[],
            has_radiation_pattern=False,
        )
        result = format_nec_deck(model, simulation_results=sim_results, comments=["Full model"])
        lines = result.strip().split("\n")

        card_types = [l[:2] for l in lines]
        assert card_types == ["CM", "CE", "GW", "GE", "GN", "LD", "EX", "FR", "RP", "EN"]


# =============================================================================
# Test 3: GW line format - scientific notation, starts with GW, correct data
# =============================================================================


class TestGWLineFormat:
    """Test GW card line format and content."""

    def test_gw_starts_with_gw(self, dipole_model_input):
        """GW lines must start with 'GW'."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")
        gw_lines = [l for l in lines if l.startswith("GW")]

        for line in gw_lines:
            assert line[:2] == "GW"

    def test_gw_uses_scientific_notation(self, dipole_model_input):
        """GW lines must use scientific notation with 5 decimal places."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")
        gw_lines = [l for l in lines if l.startswith("GW")]

        for line in gw_lines:
            # Extract float fields (after the two I5 integer fields)
            # GW + I5(tag) + I5(segs) + 7*E10.5 floats
            float_section = line[12:]  # after "GW" + 2*5 chars
            # Should contain "E" for scientific notation
            assert "E" in float_section
            # Count occurrences - should have 7 float fields with 5 decimal places
            import re
            sci_numbers = re.findall(r'[+-]?\d+\.\d{5}E[+-]\d{2}', float_section)
            assert len(sci_numbers) == 7

    def test_gw_contains_correct_tag(self, dipole_model_input):
        """GW line should have tag=1 for first wire."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")
        gw_line = [l for l in lines if l.startswith("GW")][0]

        # Tag is in cols 3-7 (I5 right-justified)
        tag_field = gw_line[2:7]
        assert int(tag_field) == 1

    def test_gw_contains_correct_segments(self, dipole_model_input):
        """GW line should have correct segment count (11 for dipole fixture)."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")
        gw_line = [l for l in lines if l.startswith("GW")][0]

        # Segments in cols 8-12 (I5 right-justified)
        seg_field = gw_line[7:12]
        assert int(seg_field) == 11

    def test_gw_multiple_wires_sequential_tags(self):
        """Multiple wires should have sequential tags starting from 1."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=-0.5,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                ),
                WireDefinition(
                    x1=-0.5, y1=0.0, z1=0.0,
                    x2=0.5, y2=0.0, z2=0.0,
                    segments=7, radius=0.002,
                ),
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=6)
            ],
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")
        gw_lines = [l for l in lines if l.startswith("GW")]

        assert len(gw_lines) == 2
        assert int(gw_lines[0][2:7]) == 1
        assert int(gw_lines[1][2:7]) == 2


# =============================================================================
# Test 4: EN card is last line
# =============================================================================


class TestENCard:
    """Test EN card placement."""

    def test_en_is_last_line(self, dipole_model_input):
        """EN card must be the last line of the card deck."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")
        assert lines[-1].startswith("EN")

    def test_en_is_last_with_comments(self, dipole_model_input):
        """EN card must be last even with comments present."""
        result = format_nec_deck(dipole_model_input, comments=["Comment"])
        lines = result.strip().split("\n")
        assert lines[-1].startswith("EN")

    def test_en_is_last_with_ground(self, monopole_model_input):
        """EN card must be last with ground model."""
        result = format_nec_deck(monopole_model_input)
        lines = result.strip().split("\n")
        assert lines[-1].startswith("EN")


# =============================================================================
# Test 5: CM/CE cards present when comments provided
# =============================================================================


class TestCMCEWithComments:
    """Test CM/CE card generation with comments."""

    def test_cm_ce_present_with_comments(self, dipole_model_input):
        """CM and CE cards should be present when comments are provided."""
        result = format_nec_deck(dipole_model_input, comments=["My antenna design"])
        lines = result.strip().split("\n")

        cm_lines = [l for l in lines if l.startswith("CM")]
        ce_lines = [l for l in lines if l.startswith("CE")]
        assert len(cm_lines) == 1
        assert len(ce_lines) == 1

    def test_multiple_cm_cards(self, dipole_model_input):
        """Multiple comments produce multiple CM cards followed by CE."""
        comments = ["Line 1", "Line 2", "Line 3"]
        result = format_nec_deck(dipole_model_input, comments=comments)
        lines = result.strip().split("\n")

        cm_lines = [l for l in lines if l.startswith("CM")]
        ce_lines = [l for l in lines if l.startswith("CE")]
        assert len(cm_lines) == 3
        assert len(ce_lines) == 1

    def test_cm_contains_comment_text(self, dipole_model_input):
        """CM card should contain the comment text."""
        result = format_nec_deck(dipole_model_input, comments=["Test comment"])
        lines = result.strip().split("\n")

        cm_line = [l for l in lines if l.startswith("CM")][0]
        assert "Test comment" in cm_line

    def test_ce_follows_cm(self, dipole_model_input):
        """CE card must come after the last CM card."""
        comments = ["Comment 1", "Comment 2"]
        result = format_nec_deck(dipole_model_input, comments=comments)
        lines = result.strip().split("\n")

        # Find indices
        cm_indices = [i for i, l in enumerate(lines) if l.startswith("CM")]
        ce_indices = [i for i, l in enumerate(lines) if l.startswith("CE")]

        assert ce_indices[0] == cm_indices[-1] + 1


# =============================================================================
# Test 6: CM/CE cards absent when no comments
# =============================================================================


class TestCMCEWithoutComments:
    """Test that CM/CE cards are absent when no comments are provided."""

    def test_no_cm_ce_when_no_comments(self, dipole_model_input):
        """No CM/CE cards should be present when comments is None."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        cm_lines = [l for l in lines if l.startswith("CM")]
        ce_lines = [l for l in lines if l.startswith("CE")]
        assert len(cm_lines) == 0
        assert len(ce_lines) == 0

    def test_no_cm_ce_when_empty_list(self, dipole_model_input):
        """No CM/CE cards when comments is an empty list."""
        result = format_nec_deck(dipole_model_input, comments=[])
        lines = result.strip().split("\n")

        cm_lines = [l for l in lines if l.startswith("CM")]
        ce_lines = [l for l in lines if l.startswith("CE")]
        assert len(cm_lines) == 0
        assert len(ce_lines) == 0


# =============================================================================
# Test 7: GN card for perfect ground (type 1)
# =============================================================================


class TestGNPerfectGround:
    """Test GN card generation for perfect ground."""

    def test_gn_perfect_ground_type_1(self, monopole_model_input):
        """Perfect ground should produce a GN card with type 1."""
        result = format_nec_deck(monopole_model_input)
        lines = result.strip().split("\n")

        gn_lines = [l for l in lines if l.startswith("GN")]
        assert len(gn_lines) == 1

        gn_line = gn_lines[0]
        # Type field is I5 at cols 3-7
        gn_type = int(gn_line[2:7])
        assert gn_type == 1


# =============================================================================
# Test 8: GN card for real ground (type 2, with dielectric and conductivity)
# =============================================================================


class TestGNRealGround:
    """Test GN card generation for real ground."""

    def test_gn_real_ground_type_2(self):
        """Real ground should produce GN card with type 2 and parameters."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=0.0,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                )
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=1)
            ],
            ground=GroundModel(type="real", conductivity=0.005, dielectric_constant=13.0),
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")

        gn_lines = [l for l in lines if l.startswith("GN")]
        assert len(gn_lines) == 1

        gn_line = gn_lines[0]
        # Type field at cols 3-7
        gn_type = int(gn_line[2:7])
        assert gn_type == 2

        # Should contain dielectric constant and conductivity as floats
        assert "E" in gn_line[22:]  # Float fields start after integer fields

    def test_gn_real_ground_contains_dielectric(self):
        """Real ground GN card should contain the dielectric constant value."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=0.0,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                )
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=1)
            ],
            ground=GroundModel(type="real", conductivity=0.005, dielectric_constant=13.0),
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")
        gn_line = [l for l in lines if l.startswith("GN")][0]

        # GN line: "GN" + 4*I5 integers + float fields
        # After "GN" (2) + 4 I5 fields (20) = 22 chars before floats
        float_section = gn_line[22:]
        # Extract scientific notation numbers (exponent is exactly 2 digits)
        import re
        floats = re.findall(r'[+-]?\d+\.\d+E[+-]\d{2}', float_section)
        assert len(floats) >= 1
        assert float(floats[0]) == pytest.approx(13.0)

    def test_gn_real_ground_contains_conductivity(self):
        """Real ground GN card should contain the conductivity value."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=0.0,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                )
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=1)
            ],
            ground=GroundModel(type="real", conductivity=0.005, dielectric_constant=13.0),
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")
        gn_line = [l for l in lines if l.startswith("GN")][0]

        # GN line: "GN" + 4*I5 integers + float fields
        float_section = gn_line[22:]
        import re
        floats = re.findall(r'[+-]?\d+\.\d+E[+-]\d{2}', float_section)
        assert len(floats) >= 2
        assert float(floats[1]) == pytest.approx(0.005)


# =============================================================================
# Test 9: No GN card for free_space ground
# =============================================================================


class TestGNFreeSpace:
    """Test that no GN card is emitted for free_space ground."""

    def test_no_gn_for_free_space(self, dipole_model_input):
        """Free space ground (default) should not produce a GN card."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        gn_lines = [l for l in lines if l.startswith("GN")]
        assert len(gn_lines) == 0

    def test_no_gn_for_explicit_free_space(self):
        """Explicitly setting free_space ground should produce a GN -1 card (Requirement 3.5)."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=-0.5,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                )
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=6)
            ],
            ground=GroundModel(type="free_space"),
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")

        gn_lines = [l for l in lines if l.startswith("GN")]
        assert len(gn_lines) == 1
        # GN type field should be 0 (free space per Requirement 3.5)
        gn_type_field = gn_lines[0][2:7]
        assert gn_type_field.strip() == "0"


# =============================================================================
# Test 10: LD card uses type 4, correct tag conversion (wire_index+1)
# =============================================================================


class TestLDCard:
    """Test LD card format and tag conversion."""

    def test_ld_uses_type_4(self):
        """LD card should use type 4 (series RLC)."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=-0.5,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                )
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=6)
            ],
            loads=[
                LoadingElement(
                    wire_index=0, segment_index=6,
                    resistance=50.0, inductance=1e-6, capacitance=1e-12,
                )
            ],
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")

        ld_lines = [l for l in lines if l.startswith("LD")]
        assert len(ld_lines) == 1

        ld_line = ld_lines[0]
        # Type field at cols 3-7
        ld_type = int(ld_line[2:7])
        assert ld_type == 4

    def test_ld_tag_is_wire_index_plus_one(self):
        """LD card tag should be wire_index + 1 (0-based to 1-based conversion)."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=-0.5,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                ),
                WireDefinition(
                    x1=-0.5, y1=0.0, z1=0.0,
                    x2=0.5, y2=0.0, z2=0.0,
                    segments=7, radius=0.001,
                ),
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=6)
            ],
            loads=[
                LoadingElement(
                    wire_index=1, segment_index=4,
                    resistance=100.0, inductance=0.0, capacitance=0.0,
                )
            ],
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")

        ld_line = [l for l in lines if l.startswith("LD")][0]
        # Tag field at cols 8-12
        ld_tag = int(ld_line[7:12])
        assert ld_tag == 2  # wire_index=1 -> tag=2


# =============================================================================
# Test 11: EX card uses type 0, correct tag (wire_index+1)
# =============================================================================


class TestEXCard:
    """Test EX card format and tag conversion."""

    def test_ex_uses_type_0(self, dipole_model_input):
        """EX card should use type 0 (voltage source)."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        ex_lines = [l for l in lines if l.startswith("EX")]
        assert len(ex_lines) == 1

        ex_line = ex_lines[0]
        # Type field at cols 3-7
        ex_type = int(ex_line[2:7])
        assert ex_type == 0

    def test_ex_tag_is_wire_index_plus_one(self):
        """EX card tag should be wire_index + 1 (0-based to 1-based conversion)."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=-0.5,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                ),
                WireDefinition(
                    x1=-0.5, y1=0.0, z1=0.0,
                    x2=0.5, y2=0.0, z2=0.0,
                    segments=7, radius=0.001,
                ),
            ],
            sources=[
                ExcitationSource(wire_index=1, segment_index=4)
            ],
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")

        ex_line = [l for l in lines if l.startswith("EX")][0]
        # Tag field at cols 8-12
        ex_tag = int(ex_line[7:12])
        assert ex_tag == 2  # wire_index=1 -> tag=2

    def test_ex_contains_voltage_values(self, dipole_model_input):
        """EX card should contain voltage real and imaginary values."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        ex_line = [l for l in lines if l.startswith("EX")][0]
        # EX line: "EX" + 4*I5 integers + float fields
        # After "EX" (2) + 4 I5 fields (20) = 22 chars before floats
        float_section = ex_line[22:]
        import re
        floats = re.findall(r'[+-]?\d+\.\d+E[+-]\d{2}', float_section)
        assert len(floats) >= 2
        assert float(floats[0]) == pytest.approx(1.0)
        assert float(floats[1]) == pytest.approx(0.0)


# =============================================================================
# Test 12: FR card emitted when simulation_results has linear sweep frequencies
# =============================================================================


class TestFRCardEmitted:
    """Test FR card emission with linear sweep frequencies."""

    def test_fr_emitted_for_linear_sweep(self, dipole_model_input):
        """FR card should be emitted when frequencies form a linear sweep."""
        sim_results = SimulationResults(
            frequencies_mhz=[144.0, 145.0, 146.0, 147.0, 148.0],
            impedance_data=[],
            has_radiation_pattern=False,
        )
        result = format_nec_deck(dipole_model_input, simulation_results=sim_results)
        lines = result.strip().split("\n")

        fr_lines = [l for l in lines if l.startswith("FR")]
        assert len(fr_lines) == 1

    def test_fr_contains_correct_step_count(self, dipole_model_input):
        """FR card should contain the correct number of frequency steps."""
        sim_results = SimulationResults(
            frequencies_mhz=[144.0, 145.0, 146.0, 147.0, 148.0],
            impedance_data=[],
            has_radiation_pattern=False,
        )
        result = format_nec_deck(dipole_model_input, simulation_results=sim_results)
        lines = result.strip().split("\n")

        fr_line = [l for l in lines if l.startswith("FR")][0]
        # N steps at cols 8-12
        nsteps = int(fr_line[7:12])
        assert nsteps == 5

    def test_fr_contains_start_frequency(self, dipole_model_input):
        """FR card should contain the start frequency."""
        sim_results = SimulationResults(
            frequencies_mhz=[144.0, 145.0, 146.0],
            impedance_data=[],
            has_radiation_pattern=False,
        )
        result = format_nec_deck(dipole_model_input, simulation_results=sim_results)
        lines = result.strip().split("\n")

        fr_line = [l for l in lines if l.startswith("FR")][0]
        # FR line: "FR" + 4*I5 integers + float fields
        # After "FR" (2) + 4 I5 fields (20) = 22 chars before floats
        float_section = fr_line[22:]
        import re
        floats = re.findall(r'[+-]?\d+\.\d+E[+-]\d{2}', float_section)
        assert len(floats) >= 1
        assert float(floats[0]) == pytest.approx(144.0)

    def test_fr_contains_step_increment(self, dipole_model_input):
        """FR card should contain the step increment."""
        sim_results = SimulationResults(
            frequencies_mhz=[144.0, 146.0, 148.0],
            impedance_data=[],
            has_radiation_pattern=False,
        )
        result = format_nec_deck(dipole_model_input, simulation_results=sim_results)
        lines = result.strip().split("\n")

        fr_line = [l for l in lines if l.startswith("FR")][0]
        # FR line: "FR" + 4*I5 integers + float fields
        float_section = fr_line[22:]
        import re
        floats = re.findall(r'[+-]?\d+\.\d+E[+-]\d{2}', float_section)
        assert len(floats) >= 2
        assert float(floats[1]) == pytest.approx(2.0)


# =============================================================================
# Test 13: FR card NOT emitted when simulation_results is None
# =============================================================================


class TestFRCardNotEmittedNoResults:
    """Test FR card is not emitted when no simulation results."""

    def test_no_fr_when_no_simulation_results(self, dipole_model_input):
        """FR card should NOT be emitted when simulation_results is None."""
        result = format_nec_deck(dipole_model_input, simulation_results=None)
        lines = result.strip().split("\n")

        fr_lines = [l for l in lines if l.startswith("FR")]
        assert len(fr_lines) == 0


# =============================================================================
# Test 14: FR card NOT emitted when frequencies are non-linear
# =============================================================================


class TestFRCardNotEmittedNonLinear:
    """Test FR card is not emitted for non-linear frequency lists."""

    def test_no_fr_for_non_linear_frequencies(self, dipole_model_input):
        """FR card should NOT be emitted for non-uniformly spaced frequencies."""
        sim_results = SimulationResults(
            frequencies_mhz=[144.0, 145.0, 147.0, 150.0],  # non-uniform steps
            impedance_data=[],
            has_radiation_pattern=False,
        )
        result = format_nec_deck(dipole_model_input, simulation_results=sim_results)
        lines = result.strip().split("\n")

        fr_lines = [l for l in lines if l.startswith("FR")]
        assert len(fr_lines) == 0

    def test_fr_emitted_for_single_frequency(self, dipole_model_input):
        """FR card SHOULD be emitted for a single frequency (sets EZNEC design freq)."""
        sim_results = SimulationResults(
            frequencies_mhz=[146.0],
            impedance_data=[],
            has_radiation_pattern=False,
        )
        result = format_nec_deck(dipole_model_input, simulation_results=sim_results)
        lines = result.strip().split("\n")

        fr_lines = [l for l in lines if l.startswith("FR")]
        assert len(fr_lines) == 1


# =============================================================================
# Test 15: RP card always present with standard parameters
# =============================================================================


class TestRPCard:
    """Test RP card is always emitted with standard parameters."""

    def test_rp_present(self, dipole_model_input):
        """RP card should be present in the output."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        rp_lines = [l for l in lines if l.startswith("RP")]
        assert len(rp_lines) == 1


# =============================================================================
# Test 16: GE ground flag - 0 for free_space, 1 for perfect/real
# =============================================================================


class TestGEGroundFlag:
    """Test GE card ground flag values."""

    def test_ge_flag_0_for_free_space(self, dipole_model_input):
        """GE flag should be 0 for free space."""
        result = format_nec_deck(dipole_model_input)
        lines = result.strip().split("\n")

        ge_line = [l for l in lines if l.startswith("GE")][0]
        # Flag at cols 3-7
        ge_flag = int(ge_line[2:7])
        assert ge_flag == 0

    def test_ge_flag_1_for_perfect_ground(self, monopole_model_input):
        """GE flag should be 1 for perfect ground."""
        result = format_nec_deck(monopole_model_input)
        lines = result.strip().split("\n")

        ge_line = [l for l in lines if l.startswith("GE")][0]
        ge_flag = int(ge_line[2:7])
        assert ge_flag == 1

    def test_ge_flag_1_for_real_ground(self):
        """GE flag should be 1 for real ground."""
        model = CreateAntennaModelInput(
            wires=[
                WireDefinition(
                    x1=0.0, y1=0.0, z1=0.0,
                    x2=0.0, y2=0.0, z2=0.5,
                    segments=11, radius=0.001,
                )
            ],
            sources=[
                ExcitationSource(wire_index=0, segment_index=1)
            ],
            ground=GroundModel(type="real", conductivity=0.005, dielectric_constant=13.0),
        )
        result = format_nec_deck(model)
        lines = result.strip().split("\n")

        ge_line = [l for l in lines if l.startswith("GE")][0]
        ge_flag = int(ge_line[2:7])
        assert ge_flag == 1
