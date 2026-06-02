"""Unit tests for NativeMetadataInput validation."""

import pytest
from pydantic import ValidationError

from nec2_mcp_server.models import NativeMetadataInput


class TestNativeMetadataInput:
    """Tests for NativeMetadataInput Pydantic model."""

    def test_valid_minimal(self):
        """Valid input with minimal values."""
        m = NativeMetadataInput(name="A", description="B", tags=["t"])
        assert m.name == "A"
        assert m.description == "B"
        assert m.tags == ["t"]

    def test_valid_at_max_bounds(self):
        """Valid input at maximum allowed lengths."""
        m = NativeMetadataInput(
            name="x" * 200,
            description="y" * 2000,
            tags=["z" * 50] * 20,
        )
        assert len(m.name) == 200
        assert len(m.description) == 2000
        assert len(m.tags) == 20
        assert all(len(t) == 50 for t in m.tags)

    def test_empty_name_rejected(self):
        """Empty name is rejected."""
        with pytest.raises(ValidationError):
            NativeMetadataInput(name="", description="valid", tags=["t"])

    def test_name_over_200_rejected(self):
        """Name over 200 chars is rejected."""
        with pytest.raises(ValidationError):
            NativeMetadataInput(name="x" * 201, description="valid", tags=["t"])

    def test_empty_description_rejected(self):
        """Empty description is rejected."""
        with pytest.raises(ValidationError):
            NativeMetadataInput(name="ok", description="", tags=["t"])

    def test_description_over_2000_rejected(self):
        """Description over 2000 chars is rejected."""
        with pytest.raises(ValidationError):
            NativeMetadataInput(name="ok", description="x" * 2001, tags=["t"])

    def test_empty_tags_rejected(self):
        """Empty tags list is rejected."""
        with pytest.raises(ValidationError):
            NativeMetadataInput(name="ok", description="ok", tags=[])

    def test_over_20_tags_rejected(self):
        """More than 20 tags is rejected."""
        with pytest.raises(ValidationError):
            NativeMetadataInput(name="ok", description="ok", tags=["t"] * 21)

    def test_empty_tag_string_rejected(self):
        """An empty string tag is rejected."""
        with pytest.raises(ValidationError):
            NativeMetadataInput(name="ok", description="ok", tags=[""])

    def test_tag_over_50_chars_rejected(self):
        """A tag over 50 chars is rejected."""
        with pytest.raises(ValidationError):
            NativeMetadataInput(name="ok", description="ok", tags=["x" * 51])

    def test_exactly_one_tag_accepted(self):
        """Exactly 1 tag is valid (lower bound)."""
        m = NativeMetadataInput(name="ok", description="ok", tags=["single"])
        assert m.tags == ["single"]

    def test_tag_exactly_50_chars_accepted(self):
        """A tag of exactly 50 chars is valid (upper bound)."""
        m = NativeMetadataInput(name="ok", description="ok", tags=["a" * 50])
        assert len(m.tags[0]) == 50
