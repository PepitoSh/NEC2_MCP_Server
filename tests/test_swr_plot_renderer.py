"""Unit tests for MatplotlibRenderer.render_swr_plot().

Tests SWR plot generation including SVG/PNG output formats,
watermark application, and proper handling of bandwidth edges.
"""

import io

import pytest

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.protocol import PlotResult2D
from nec2_mcp_server.renderers.watermark import WatermarkConfig


@pytest.fixture
def renderer() -> MatplotlibRenderer:
    """Create a fresh MatplotlibRenderer instance."""
    return MatplotlibRenderer()


@pytest.fixture
def sample_swr_data() -> dict:
    """Sample SWR data simulating a dipole near resonance."""
    frequencies = [140.0, 142.0, 144.0, 145.0, 146.0, 147.0, 148.0, 150.0, 152.0]
    swr_values = [3.5, 2.8, 1.8, 1.3, 1.05, 1.3, 1.8, 2.8, 3.5]
    return {
        "frequencies_mhz": frequencies,
        "swr_values": swr_values,
        "min_swr_freq": 146.0,
        "bandwidth_edges": (144.0, 148.0),
    }


class TestRenderSwrPlotSvg:
    """Tests for SVG output format."""

    def test_returns_plot_result_2d(self, renderer, sample_swr_data):
        """render_swr_plot returns a PlotResult2D instance."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
        )
        assert isinstance(result, PlotResult2D)

    def test_svg_mime_type(self, renderer, sample_swr_data):
        """SVG format produces image/svg+xml MIME type."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
        )
        assert result.mime_type == "image/svg+xml"

    def test_svg_contains_valid_content(self, renderer, sample_swr_data):
        """SVG output contains valid SVG XML content."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
        )
        svg_text = result.image_bytes.decode("utf-8")
        assert "<svg" in svg_text
        assert "</svg>" in svg_text

    def test_svg_has_nonzero_bytes(self, renderer, sample_swr_data):
        """SVG output produces non-empty bytes."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
        )
        assert len(result.image_bytes) > 0

    def test_dimensions_are_800x600(self, renderer, sample_swr_data):
        """Default dimensions are 800x600 pixels."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
        )
        assert result.width_px == 800
        assert result.height_px == 600


class TestRenderSwrPlotPng:
    """Tests for PNG output format."""

    def test_png_mime_type(self, renderer, sample_swr_data):
        """PNG format produces image/png MIME type."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="png",
        )
        assert result.mime_type == "image/png"

    def test_png_has_valid_header(self, renderer, sample_swr_data):
        """PNG output starts with PNG magic bytes."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="png",
        )
        # PNG magic bytes
        assert result.image_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    def test_png_dimensions(self, renderer, sample_swr_data):
        """PNG output has 800x600 dimensions."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="png",
        )
        assert result.width_px == 800
        assert result.height_px == 600


class TestRenderSwrPlotBandwidthEdges:
    """Tests for bandwidth edges handling."""

    def test_no_bandwidth_edges(self, renderer, sample_swr_data):
        """Plot renders successfully without bandwidth edges."""
        sample_swr_data["bandwidth_edges"] = None
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
        )
        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0

    def test_with_bandwidth_edges(self, renderer, sample_swr_data):
        """Plot renders successfully with bandwidth edges."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
        )
        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0


class TestRenderSwrPlotWatermark:
    """Tests for watermark application."""

    def test_text_watermark_appears_in_svg(self, renderer, sample_swr_data):
        """Text watermark content appears in SVG output."""
        wm = WatermarkConfig(text="NEC2 MCP Server", opacity=0.15)
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
            watermark=wm,
        )
        svg_text = result.image_bytes.decode("utf-8")
        assert "NEC2 MCP Server" in svg_text

    def test_no_watermark_when_none(self, renderer, sample_swr_data):
        """No watermark text present when watermark is None."""
        result = renderer.render_swr_plot(
            **sample_swr_data,
            format="svg",
            watermark=None,
        )
        svg_text = result.image_bytes.decode("utf-8")
        # Should not contain typical watermark text
        assert "NEC2 MCP Server" not in svg_text

    def test_watermark_with_different_positions(self, renderer, sample_swr_data):
        """Watermark renders at different positions without error."""
        for position in ["bottom_right", "bottom_left", "top_right", "top_left", "center"]:
            wm = WatermarkConfig(text="Test", opacity=0.15, position=position)
            result = renderer.render_swr_plot(
                **sample_swr_data,
                format="svg",
                watermark=wm,
            )
            assert isinstance(result, PlotResult2D)


class TestRenderSwrPlotEdgeCases:
    """Tests for edge cases."""

    def test_two_frequency_points(self, renderer):
        """Minimum case: two frequency points."""
        result = renderer.render_swr_plot(
            frequencies_mhz=[144.0, 148.0],
            swr_values=[2.0, 2.0],
            min_swr_freq=144.0,
            bandwidth_edges=None,
            format="svg",
        )
        assert isinstance(result, PlotResult2D)

    def test_min_swr_freq_not_exact_match(self, renderer):
        """Handles case where min_swr_freq doesn't exactly match a data point."""
        result = renderer.render_swr_plot(
            frequencies_mhz=[144.0, 145.0, 146.0, 147.0, 148.0],
            swr_values=[2.5, 1.8, 1.2, 1.5, 2.5],
            min_swr_freq=146.1,  # Close but not exact match
            bandwidth_edges=None,
            format="svg",
        )
        assert isinstance(result, PlotResult2D)

    def test_high_swr_values(self, renderer):
        """Handles high SWR values without errors."""
        result = renderer.render_swr_plot(
            frequencies_mhz=[140.0, 145.0, 150.0],
            swr_values=[10.0, 5.0, 10.0],
            min_swr_freq=145.0,
            bandwidth_edges=None,
            format="svg",
        )
        assert isinstance(result, PlotResult2D)
