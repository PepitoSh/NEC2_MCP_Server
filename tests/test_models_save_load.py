"""Unit tests for SaveModelInput and LoadModelInput validation."""

import pytest
from pydantic import ValidationError

from nec2_mcp_server.models import SaveModelInput, LoadModelInput


class TestSaveModelInput:
    """Tests for SaveModelInput Pydantic model."""

    def test_valid_native_format_with_metadata(self):
        """Valid native format with metadata accepted."""
        inp = SaveModelInput(
            format="native",
            metadata={
                "name": "My Antenna",
                "description": "A test antenna design",
                "tags": ["dipole", "vhf"],
            },
        )
        assert inp.format == "native"
        assert inp.metadata is not None
        assert inp.metadata.name == "My Antenna"

    def test_valid_nec_format_with_comments(self):
        """Valid nec format with comments accepted."""
        inp = SaveModelInput(
            format="nec",
            comments=["Designed by AI", "2m band dipole"],
        )
        assert inp.format == "nec"
        assert inp.comments == ["Designed by AI", "2m band dipole"]

    def test_valid_nec_format_without_comments(self):
        """Valid nec format without comments (None) accepted."""
        inp = SaveModelInput(format="nec", comments=None)
        assert inp.format == "nec"
        assert inp.comments is None

    def test_invalid_format_value_rejected(self):
        """Invalid format value is rejected."""
        with pytest.raises(ValidationError, match="format"):
            SaveModelInput(format="xml")

    def test_comments_over_20_items_rejected(self):
        """More than 20 comments is rejected."""
        with pytest.raises(ValidationError, match="20"):
            SaveModelInput(format="nec", comments=["comment"] * 21)

    def test_comment_string_over_76_chars_rejected(self):
        """A comment string over 76 chars is rejected."""
        with pytest.raises(ValidationError, match="76"):
            SaveModelInput(format="nec", comments=["x" * 77])

    def test_exactly_20_comments_accepted(self):
        """Exactly 20 comments accepted (boundary)."""
        inp = SaveModelInput(format="nec", comments=["ok"] * 20)
        assert len(inp.comments) == 20

    def test_exactly_76_char_comment_accepted(self):
        """Exactly 76-char comment accepted (boundary)."""
        inp = SaveModelInput(format="nec", comments=["a" * 76])
        assert len(inp.comments[0]) == 76


class TestLoadModelInput:
    """Tests for LoadModelInput Pydantic model."""

    def test_valid_native_format_with_content(self):
        """Valid native format with content accepted."""
        inp = LoadModelInput(format="native", content='{"schema_version": "1.0"}')
        assert inp.format == "native"
        assert inp.content == '{"schema_version": "1.0"}'

    def test_valid_nec_format_with_content(self):
        """Valid nec format with content accepted."""
        inp = LoadModelInput(format="nec", content="GW    1   21 0.00000E+00")
        assert inp.format == "nec"

    def test_invalid_format_value_rejected(self):
        """Invalid format value is rejected."""
        with pytest.raises(ValidationError, match="format"):
            LoadModelInput(format="csv", content="data")

    def test_native_content_exactly_5000000_chars_accepted(self):
        """Native content at exactly 5,000,000 chars accepted."""
        content = "x" * 5_000_000
        inp = LoadModelInput(format="native", content=content)
        assert len(inp.content) == 5_000_000

    def test_native_content_5000001_chars_rejected(self):
        """Native content at 5,000,001 chars rejected."""
        content = "x" * 5_000_001
        with pytest.raises(ValidationError, match="Content exceeds maximum size"):
            LoadModelInput(format="native", content=content)

    def test_nec_content_exactly_1000000_chars_accepted(self):
        """NEC content at exactly 1,000,000 chars accepted."""
        content = "x" * 1_000_000
        inp = LoadModelInput(format="nec", content=content)
        assert len(inp.content) == 1_000_000

    def test_nec_content_1000001_chars_rejected(self):
        """NEC content at 1,000,001 chars rejected."""
        content = "x" * 1_000_001
        with pytest.raises(ValidationError, match="Content exceeds maximum size"):
            LoadModelInput(format="nec", content=content)

    def test_empty_content_accepted(self):
        """Empty content accepted (parser handles it later)."""
        inp = LoadModelInput(format="native", content="")
        assert inp.content == ""
