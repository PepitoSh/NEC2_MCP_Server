"""Unit tests for impedance plot rendering in MatplotlibRenderer."""

import pytest

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.protocol import PlotResult2D
from nec2_mcp_server.renderers.watermark import WatermarkConfig


@pytest.fixture
def renderer():
    return MatplotlibRenderer()


class TestImpedancePlotRendering:
    """Tests for render_impedance_plot method."""

    def test_basic_svg_output(self, renderer):
        """Renders an impedance plot as SVG with basic data."""
        frequencies = [140.0, 145.0, 150.0]
        resistances = [50.0, 72.0, 45.0]
        reactances = [-10.0, 0.5, 15.0]

        result = renderer.render_impedance_plot(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert result.mime_type == "image/svg+xml"
        assert result.width_px == 800
        assert result.height_px == 600
        assert len(result.image_bytes) > 0
        svg_content = result.image_bytes.decode("utf-8")
        assert "<svg" in svg_content

    def test_basic_png_output(self, renderer):
        """Renders an impedance plot as PNG."""
        frequencies = [140.0, 145.0, 150.0]
        resistances = [50.0, 72.0, 45.0]
        reactances = [-10.0, 0.5, 15.0]

        result = renderer.render_impedance_plot(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            format="png",
        )

        assert isinstance(result, PlotResult2D)
        assert result.mime_type == "image/png"
        assert result.width_px == 800
        assert result.height_px == 600
        assert len(result.image_bytes) > 0
        # PNG magic bytes
        assert result.image_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    def test_svg_contains_axis_labels(self, renderer):
        """SVG output should contain frequency and impedance axis labels."""
        frequencies = [140.0, 142.0, 144.0, 146.0, 148.0, 150.0]
        resistances = [50.0, 55.0, 72.0, 60.0, 45.0, 40.0]
        reactances = [-10.0, -5.0, 0.5, 8.0, 15.0, 20.0]

        result = renderer.render_impedance_plot(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            format="svg",
        )

        svg_content = result.image_bytes.decode("utf-8")
        assert "Frequency (MHz)" in svg_content
        assert "Impedance" in svg_content

    def test_svg_contains_legend_labels(self, renderer):
        """SVG output should contain R and X legend labels."""
        frequencies = [140.0, 145.0, 150.0]
        resistances = [50.0, 72.0, 45.0]
        reactances = [-10.0, 0.5, 15.0]

        result = renderer.render_impedance_plot(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            format="svg",
        )

        svg_content = result.image_bytes.decode("utf-8")
        # Legend should contain R and X labels with ohm symbol
        assert "R" in svg_content
        assert "X" in svg_content

    def test_distinct_line_styles(self, renderer):
        """SVG should contain dashed line style for the X trace."""
        frequencies = [140.0, 145.0, 150.0]
        resistances = [50.0, 72.0, 45.0]
        reactances = [-10.0, 0.5, 15.0]

        result = renderer.render_impedance_plot(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            format="svg",
        )

        svg_content = result.image_bytes.decode("utf-8")
        # In matplotlib SVG, dashed lines show up as stroke-dasharray
        assert "stroke-dasharray" in svg_content or "dashed" in svg_content.lower()

    def test_watermark_text_applied(self, renderer):
        """Watermark text should appear in the SVG output."""
        wm = WatermarkConfig(text="NEC2 Server")

        result = renderer.render_impedance_plot(
            frequencies_mhz=[140.0, 145.0, 150.0],
            resistances=[50.0, 72.0, 45.0],
            reactances=[-10.0, 0.5, 15.0],
            format="svg",
            watermark=wm,
        )

        svg_content = result.image_bytes.decode("utf-8")
        assert "NEC2 Server" in svg_content

    def test_no_watermark_when_none(self, renderer):
        """No watermark text when watermark is None."""
        result = renderer.render_impedance_plot(
            frequencies_mhz=[140.0, 145.0, 150.0],
            resistances=[50.0, 72.0, 45.0],
            reactances=[-10.0, 0.5, 15.0],
            format="svg",
            watermark=None,
        )

        svg_content = result.image_bytes.decode("utf-8")
        assert "NEC2 Server" not in svg_content

    def test_dimensions_bounded(self, renderer):
        """Width and height should be within valid bounds (200-4096)."""
        result = renderer.render_impedance_plot(
            frequencies_mhz=[140.0, 145.0, 150.0],
            resistances=[50.0, 72.0, 45.0],
            reactances=[-10.0, 0.5, 15.0],
            format="svg",
        )

        assert 200 <= result.width_px <= 4096
        assert 200 <= result.height_px <= 4096

    def test_many_frequency_points(self, renderer):
        """Should handle many frequency points gracefully."""
        import numpy as np

        freqs = list(np.linspace(100.0, 200.0, 50))
        resistances = [50.0 + 10.0 * np.sin(f / 10.0) for f in freqs]
        reactances = [20.0 * np.cos(f / 10.0) for f in freqs]

        result = renderer.render_impedance_plot(
            frequencies_mhz=freqs,
            resistances=resistances,
            reactances=reactances,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0

    def test_negative_reactance_values(self, renderer):
        """Should handle negative reactance values (capacitive) correctly."""
        frequencies = [140.0, 145.0, 150.0]
        resistances = [50.0, 60.0, 70.0]
        reactances = [-30.0, -20.0, -10.0]

        result = renderer.render_impedance_plot(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0

    def test_zero_crossing_reactance(self, renderer):
        """Should render correctly when reactance crosses zero (resonance)."""
        frequencies = [144.0, 145.0, 146.0, 147.0, 148.0]
        resistances = [45.0, 48.0, 50.0, 52.0, 55.0]
        reactances = [-15.0, -7.0, 0.0, 8.0, 16.0]

        result = renderer.render_impedance_plot(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0
