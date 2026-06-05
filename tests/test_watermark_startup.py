"""Unit tests for watermark configuration loading at server startup.

Tests the _load_watermark_config function in server.py which reads
environment variables and validates them into a WatermarkConfig instance.

Requirements: 8.7, 8.8
"""

import os
from unittest.mock import patch

import pytest

from nec2_mcp_server.server import _load_watermark_config
from nec2_mcp_server.renderers.watermark import WatermarkConfig


class TestLoadWatermarkConfigDisabled:
    """Tests for watermark disabled (no env vars set) — Requirement 8.8."""

    def test_returns_none_when_no_env_vars(self):
        """When neither text nor image is set, watermark is disabled."""
        env = {}
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert result is None

    def test_returns_none_when_only_opacity_set(self):
        """Opacity alone doesn't enable watermarking without text/image."""
        env = {"NEC2_WATERMARK_OPACITY": "0.3"}
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert result is None

    def test_returns_none_when_only_position_set(self):
        """Position alone doesn't enable watermarking."""
        env = {"NEC2_WATERMARK_POSITION": "center"}
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert result is None


class TestLoadWatermarkConfigText:
    """Tests for text watermark configuration — Requirement 8.7."""

    def test_text_only_with_defaults(self):
        """Text watermark uses defaults for opacity, position, font_size."""
        env = {"NEC2_WATERMARK_TEXT": "NEC2 Server"}
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert isinstance(result, WatermarkConfig)
        assert result.text == "NEC2 Server"
        assert result.image_base64 is None
        assert result.opacity == 0.15
        assert result.position == "bottom_right"
        assert result.font_size_px == 10

    def test_text_with_custom_opacity(self):
        env = {"NEC2_WATERMARK_TEXT": "Brand", "NEC2_WATERMARK_OPACITY": "0.25"}
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert result.opacity == 0.25

    def test_text_with_custom_position(self):
        env = {"NEC2_WATERMARK_TEXT": "Brand", "NEC2_WATERMARK_POSITION": "top_left"}
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert result.position == "top_left"

    def test_text_with_custom_font_size(self):
        env = {"NEC2_WATERMARK_TEXT": "Brand", "NEC2_WATERMARK_FONT_SIZE_PX": "16"}
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert result.font_size_px == 16

    def test_text_with_all_options(self):
        env = {
            "NEC2_WATERMARK_TEXT": "MyApp",
            "NEC2_WATERMARK_OPACITY": "0.4",
            "NEC2_WATERMARK_POSITION": "center",
            "NEC2_WATERMARK_FONT_SIZE_PX": "12",
        }
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert result.text == "MyApp"
        assert result.opacity == 0.4
        assert result.position == "center"
        assert result.font_size_px == 12


class TestLoadWatermarkConfigImage:
    """Tests for image watermark configuration — Requirement 8.7."""

    def test_image_only_with_defaults(self):
        env = {"NEC2_WATERMARK_IMAGE_BASE64": "iVBORw0KGgo="}
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert isinstance(result, WatermarkConfig)
        assert result.text is None
        assert result.image_base64 == "iVBORw0KGgo="
        assert result.opacity == 0.15
        assert result.position == "bottom_right"

    def test_image_with_custom_opacity(self):
        env = {
            "NEC2_WATERMARK_IMAGE_BASE64": "iVBORw0KGgo=",
            "NEC2_WATERMARK_OPACITY": "0.1",
        }
        with patch.dict(os.environ, env, clear=True):
            result = _load_watermark_config()
        assert result.opacity == 0.1


class TestLoadWatermarkConfigValidationErrors:
    """Tests for validation failures at startup — Requirement 8.7."""

    def test_both_text_and_image_exits(self):
        """Setting both text and image_base64 should exit with code 1."""
        env = {
            "NEC2_WATERMARK_TEXT": "Brand",
            "NEC2_WATERMARK_IMAGE_BASE64": "abc123",
        }
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(SystemExit) as exc_info:
                _load_watermark_config()
            assert exc_info.value.code == 1

    def test_invalid_opacity_non_numeric_exits(self):
        """Non-numeric opacity should exit with code 1."""
        env = {
            "NEC2_WATERMARK_TEXT": "Brand",
            "NEC2_WATERMARK_OPACITY": "not_a_number",
        }
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(SystemExit) as exc_info:
                _load_watermark_config()
            assert exc_info.value.code == 1

    def test_invalid_opacity_out_of_range_exits(self):
        """Opacity outside [0.05, 0.5] should exit with code 1."""
        env = {
            "NEC2_WATERMARK_TEXT": "Brand",
            "NEC2_WATERMARK_OPACITY": "0.9",
        }
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(SystemExit) as exc_info:
                _load_watermark_config()
            assert exc_info.value.code == 1

    def test_invalid_position_exits(self):
        """Invalid position value should exit with code 1."""
        env = {
            "NEC2_WATERMARK_TEXT": "Brand",
            "NEC2_WATERMARK_POSITION": "middle",
        }
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(SystemExit) as exc_info:
                _load_watermark_config()
            assert exc_info.value.code == 1

    def test_invalid_font_size_non_integer_exits(self):
        """Non-integer font size should exit with code 1."""
        env = {
            "NEC2_WATERMARK_TEXT": "Brand",
            "NEC2_WATERMARK_FONT_SIZE_PX": "abc",
        }
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(SystemExit) as exc_info:
                _load_watermark_config()
            assert exc_info.value.code == 1

    def test_invalid_font_size_zero_exits(self):
        """Zero font size should exit with code 1."""
        env = {
            "NEC2_WATERMARK_TEXT": "Brand",
            "NEC2_WATERMARK_FONT_SIZE_PX": "0",
        }
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(SystemExit) as exc_info:
                _load_watermark_config()
            assert exc_info.value.code == 1


class TestWatermarkConfigAccessibleToToolHandlers:
    """Tests that watermark config is accessible from tools module — Requirement 8.7."""

    def test_set_and_get_watermark_config(self):
        """set_watermark_config and get_watermark_config work as expected."""
        from nec2_mcp_server import tools

        config = WatermarkConfig(text="TestBrand")
        tools.set_watermark_config(config)
        assert tools.get_watermark_config() is config

    def test_set_watermark_config_none(self):
        """Setting None disables watermarking."""
        from nec2_mcp_server import tools

        tools.set_watermark_config(None)
        assert tools.get_watermark_config() is None
