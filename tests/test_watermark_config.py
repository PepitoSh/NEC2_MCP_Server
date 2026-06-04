"""Unit tests for WatermarkConfig validation.

Tests the WatermarkConfig dataclass including:
- Exactly one of text/image_base64 must be set (Requirement 8.2)
- Opacity range validation [0.05, 0.5] (Requirement 8.3)
- Position enum validation (Requirement 8.4)
- Font size must be positive
"""

import pytest
from pydantic import ValidationError

from nec2_mcp_server.renderers.watermark import WatermarkConfig


class TestWatermarkConfigValid:
    """Tests for valid WatermarkConfig construction."""

    def test_text_watermark_defaults(self):
        config = WatermarkConfig(text="My Brand")
        assert config.text == "My Brand"
        assert config.image_base64 is None
        assert config.opacity == 0.15
        assert config.position == "bottom_right"
        assert config.font_size_px == 10

    def test_image_watermark_defaults(self):
        config = WatermarkConfig(image_base64="iVBORw0KGgo=")
        assert config.text is None
        assert config.image_base64 == "iVBORw0KGgo="
        assert config.opacity == 0.15
        assert config.position == "bottom_right"
        assert config.font_size_px == 10

    def test_text_with_custom_opacity(self):
        config = WatermarkConfig(text="Test", opacity=0.3)
        assert config.opacity == 0.3

    def test_text_with_min_opacity(self):
        config = WatermarkConfig(text="Test", opacity=0.05)
        assert config.opacity == 0.05

    def test_text_with_max_opacity(self):
        config = WatermarkConfig(text="Test", opacity=0.5)
        assert config.opacity == 0.5

    def test_all_valid_positions(self):
        positions = ["bottom_right", "bottom_left", "top_right", "top_left", "center"]
        for pos in positions:
            config = WatermarkConfig(text="Test", position=pos)
            assert config.position == pos

    def test_custom_font_size(self):
        config = WatermarkConfig(text="Test", font_size_px=24)
        assert config.font_size_px == 24


class TestWatermarkConfigTextXorImage:
    """Tests for the exactly-one-of text/image_base64 constraint."""

    def test_neither_text_nor_image_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            WatermarkConfig()
        assert "exactly one" in str(exc_info.value).lower() or "text" in str(exc_info.value).lower()

    def test_both_text_and_image_raises(self):
        with pytest.raises(ValidationError) as exc_info:
            WatermarkConfig(text="Brand", image_base64="iVBORw0KGgo=")
        assert "exactly one" in str(exc_info.value).lower() or "not both" in str(exc_info.value).lower()


class TestWatermarkConfigOpacityValidation:
    """Tests for opacity range [0.05, 0.5]."""

    def test_opacity_below_min_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", opacity=0.04)

    def test_opacity_above_max_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", opacity=0.51)

    def test_opacity_zero_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", opacity=0.0)

    def test_opacity_negative_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", opacity=-0.1)

    def test_opacity_one_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", opacity=1.0)


class TestWatermarkConfigPositionValidation:
    """Tests for position enum validation."""

    def test_invalid_position_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", position="middle")

    def test_empty_position_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", position="")


class TestWatermarkConfigFontSizeValidation:
    """Tests for font_size_px validation."""

    def test_zero_font_size_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", font_size_px=0)

    def test_negative_font_size_raises(self):
        with pytest.raises(ValidationError):
            WatermarkConfig(text="Test", font_size_px=-1)
