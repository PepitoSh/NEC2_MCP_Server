"""Unit tests for the rectangular radiation pattern rendering."""

import math

import pytest

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.protocol import PlotResult2D
from nec2_mcp_server.renderers.watermark import WatermarkConfig


@pytest.fixture
def renderer():
    """Create a MatplotlibRenderer instance for testing."""
    return MatplotlibRenderer()


@pytest.fixture
def sample_pattern():
    """A simple cosine-squared radiation pattern for testing."""
    angles = list(range(0, 361, 5))
    gains = [
        5.0 * math.cos(math.radians(a)) ** 2 - 10.0
        for a in angles
    ]
    return angles, gains


class TestRectangularPatternBasic:
    """Tests for basic rectangular pattern rendering."""

    def test_returns_plot_result_2d(self, renderer, sample_pattern):
        """Render should return a PlotResult2D instance."""
        angles, gains = sample_pattern
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format="svg",
            watermark=None,
        )
        assert isinstance(result, PlotResult2D)

    def test_svg_output_format(self, renderer, sample_pattern):
        """SVG format should produce SVG MIME type and non-empty bytes."""
        angles, gains = sample_pattern
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format="svg",
            watermark=None,
        )
        assert result.mime_type == "image/svg+xml"
        assert len(result.image_bytes) > 0
        # SVG content should contain svg elements
        content = result.image_bytes.decode("utf-8")
        assert "<svg" in content

    def test_png_output_format(self, renderer, sample_pattern):
        """PNG format should produce PNG MIME type and non-empty bytes."""
        angles, gains = sample_pattern
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format="png",
            watermark=None,
        )
        assert result.mime_type == "image/png"
        assert len(result.image_bytes) > 0
        # PNG files start with the PNG magic bytes
        assert result.image_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    def test_dimensions_are_positive(self, renderer, sample_pattern):
        """Output dimensions should be positive integers within bounds."""
        angles, gains = sample_pattern
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format="svg",
            watermark=None,
        )
        assert 200 <= result.width_px <= 4096
        assert 200 <= result.height_px <= 4096

    def test_default_dimensions(self, renderer, sample_pattern):
        """Default dimensions should be 800x600."""
        angles, gains = sample_pattern
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format="svg",
            watermark=None,
        )
        assert result.width_px == 800
        assert result.height_px == 600


class TestRectangularPatternDualTrace:
    """Tests for dual trace (both planes) rendering."""

    def test_dual_trace_renders_successfully(self, renderer, sample_pattern):
        """Dual trace with second_trace should not raise."""
        angles, gains = sample_pattern
        # Second trace: shifted pattern
        angles2 = list(range(0, 361, 5))
        gains2 = [
            3.0 * math.cos(math.radians(a + 45)) ** 2 - 12.0
            for a in angles2
        ]
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=(angles2, gains2, "H-plane"),
            format="svg",
            watermark=None,
        )
        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0

    def test_dual_trace_svg_contains_legend(self, renderer, sample_pattern):
        """SVG output with dual trace should contain legend labels."""
        angles, gains = sample_pattern
        angles2 = list(range(0, 361, 5))
        gains2 = [
            3.0 * math.cos(math.radians(a + 45)) ** 2 - 12.0
            for a in angles2
        ]
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=(angles2, gains2, "H-plane"),
            format="svg",
            watermark=None,
        )
        content = result.image_bytes.decode("utf-8")
        assert "E-plane" in content
        assert "H-plane" in content


class TestRectangularPatternWatermark:
    """Tests for watermark application."""

    def test_text_watermark_appears_in_svg(self, renderer, sample_pattern):
        """Text watermark should appear in SVG output."""
        angles, gains = sample_pattern
        wm = WatermarkConfig(text="TestWatermark", opacity=0.15)
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format="svg",
            watermark=wm,
        )
        content = result.image_bytes.decode("utf-8")
        assert "TestWatermark" in content

    def test_no_watermark_when_none(self, renderer, sample_pattern):
        """No watermark text should appear when watermark is None."""
        angles, gains = sample_pattern
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format="svg",
            watermark=None,
        )
        content = result.image_bytes.decode("utf-8")
        assert "TestWatermark" not in content


class TestRectangularPatternAxisLabels:
    """Tests for axis labels and title."""

    def test_svg_contains_axis_labels(self, renderer, sample_pattern):
        """SVG output should contain axis labels."""
        angles, gains = sample_pattern
        result = renderer.render_rectangular_pattern(
            angles_deg=angles,
            gains_dbi=gains,
            plane_label="E-plane",
            second_trace=None,
            format="svg",
            watermark=None,
        )
        content = result.image_bytes.decode("utf-8")
        assert "Angle (degrees)" in content
        assert "Gain (dBi)" in content
