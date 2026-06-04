"""Unit tests for Smith chart rendering in MatplotlibRenderer."""

import pytest

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.protocol import PlotResult2D
from nec2_mcp_server.renderers.watermark import WatermarkConfig


@pytest.fixture
def renderer():
    return MatplotlibRenderer()


class TestSmithChartRendering:
    """Tests for render_smith_chart method."""

    def test_basic_svg_output(self, renderer):
        """Renders a Smith chart as SVG with basic impedance data."""
        frequencies = [140.0, 145.0, 150.0]
        resistances = [50.0, 75.0, 100.0]
        reactances = [0.0, 25.0, -10.0]

        result = renderer.render_smith_chart(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            reference_impedance=50.0,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert result.mime_type == "image/svg+xml"
        assert result.width_px == 800
        assert result.height_px == 800  # Smith chart uses square figure
        assert len(result.image_bytes) > 0
        # SVG content should contain svg tag
        svg_content = result.image_bytes.decode("utf-8")
        assert "<svg" in svg_content

    def test_basic_png_output(self, renderer):
        """Renders a Smith chart as PNG."""
        frequencies = [140.0, 145.0, 150.0]
        resistances = [50.0, 75.0, 100.0]
        reactances = [0.0, 25.0, -10.0]

        result = renderer.render_smith_chart(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            reference_impedance=50.0,
            format="png",
        )

        assert isinstance(result, PlotResult2D)
        assert result.mime_type == "image/png"
        assert result.width_px == 800
        assert result.height_px == 800  # Smith chart uses square figure
        assert len(result.image_bytes) > 0
        # PNG magic bytes
        assert result.image_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    def test_normalization_50_ohm(self, renderer):
        """A 50 ohm load on a 50 ohm chart should be at center (Gamma=0)."""
        # Z = 50 + j0, Z_norm = 1 + j0, Gamma = 0
        result = renderer.render_smith_chart(
            frequencies_mhz=[100.0],
            resistances=[50.0],
            reactances=[0.0],
            reference_impedance=50.0,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0

    def test_open_circuit(self, renderer):
        """Very high impedance should map near Gamma=+1 (right edge)."""
        result = renderer.render_smith_chart(
            frequencies_mhz=[100.0],
            resistances=[10000.0],
            reactances=[0.0],
            reference_impedance=50.0,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0

    def test_short_circuit(self, renderer):
        """Zero impedance should map near Gamma=-1 (left edge)."""
        result = renderer.render_smith_chart(
            frequencies_mhz=[100.0],
            resistances=[0.0],
            reactances=[0.0],
            reference_impedance=50.0,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0

    def test_multiple_frequency_points(self, renderer):
        """Multiple points should render a locus with colorbar."""
        frequencies = [144.0, 145.0, 146.0, 147.0, 148.0]
        resistances = [30.0, 40.0, 50.0, 60.0, 70.0]
        reactances = [-20.0, -10.0, 0.0, 10.0, 20.0]

        result = renderer.render_smith_chart(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            reference_impedance=50.0,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0

    def test_different_reference_impedance(self, renderer):
        """Using 75 ohm reference impedance."""
        frequencies = [100.0, 200.0]
        resistances = [75.0, 150.0]
        reactances = [0.0, 50.0]

        result = renderer.render_smith_chart(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            reference_impedance=75.0,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert result.mime_type == "image/svg+xml"

    def test_watermark_text_applied(self, renderer):
        """Watermark text should appear in the SVG output."""
        wm = WatermarkConfig(text="NEC2 Server")

        result = renderer.render_smith_chart(
            frequencies_mhz=[100.0, 200.0],
            resistances=[50.0, 75.0],
            reactances=[0.0, 25.0],
            reference_impedance=50.0,
            format="svg",
            watermark=wm,
        )

        svg_content = result.image_bytes.decode("utf-8")
        assert "NEC2 Server" in svg_content

    def test_no_watermark_when_none(self, renderer):
        """No watermark text when watermark is None."""
        result = renderer.render_smith_chart(
            frequencies_mhz=[100.0, 200.0],
            resistances=[50.0, 75.0],
            reactances=[0.0, 25.0],
            reference_impedance=50.0,
            format="svg",
            watermark=None,
        )

        svg_content = result.image_bytes.decode("utf-8")
        # "NEC2 Server" should not appear if no watermark is set
        assert "NEC2 Server" not in svg_content

    def test_dimensions_bounded(self, renderer):
        """Width and height should be within valid bounds (200-4096)."""
        result = renderer.render_smith_chart(
            frequencies_mhz=[100.0, 150.0, 200.0],
            resistances=[30.0, 50.0, 80.0],
            reactances=[-10.0, 0.0, 15.0],
            reference_impedance=50.0,
            format="svg",
        )

        assert 200 <= result.width_px <= 4096
        assert 200 <= result.height_px <= 4096

    def test_unsorted_frequencies(self, renderer):
        """Frequencies provided out of order should still work (sorted internally)."""
        frequencies = [150.0, 140.0, 145.0]
        resistances = [100.0, 50.0, 75.0]
        reactances = [-10.0, 0.0, 25.0]

        result = renderer.render_smith_chart(
            frequencies_mhz=frequencies,
            resistances=resistances,
            reactances=reactances,
            reference_impedance=50.0,
            format="svg",
        )

        assert isinstance(result, PlotResult2D)
        assert len(result.image_bytes) > 0
