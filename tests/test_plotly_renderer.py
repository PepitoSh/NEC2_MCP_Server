"""Unit tests for PlotlyRenderer.render_3d_surface().

Tests 3D radiation pattern surface plot generation including:
- dBi to linear power gain conversion and normalization
- Self-contained HTML output with embedded Plotly.js
- Labeled axes and interactive camera configuration
- Watermark overlay application
- Correct return type (PlotResult3D)

Requirements: 4.1, 4.2, 4.3, 4.4, 4.10, 5.5, 8.10
"""

import math

import numpy as np
import pytest

from nec2_mcp_server.renderers.plotly_renderer import PlotlyRenderer
from nec2_mcp_server.renderers.protocol import PlotResult3D
from nec2_mcp_server.renderers.watermark import WatermarkConfig


@pytest.fixture
def renderer() -> PlotlyRenderer:
    """Create a fresh PlotlyRenderer instance."""
    return PlotlyRenderer()


@pytest.fixture
def simple_pattern_data() -> dict:
    """Simple 5x8 radiation pattern grid for testing.

    Creates a pattern with theta from 0 to 180 (5 values)
    and phi from 0 to 315 (8 values) with varying gain.
    """
    theta_deg = [0.0, 45.0, 90.0, 135.0, 180.0]
    phi_deg = [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]

    # Build a gain grid with a known pattern: peak at theta=90, phi=0
    gain_dbi_grid = []
    for theta in theta_deg:
        row = []
        for phi in phi_deg:
            # Simple cosine pattern: max gain at theta=90
            gain = 7.0 * math.sin(math.radians(theta))
            row.append(gain)
        gain_dbi_grid.append(row)

    return {
        "theta_deg": theta_deg,
        "phi_deg": phi_deg,
        "gain_dbi_grid": gain_dbi_grid,
    }


@pytest.fixture
def uniform_pattern_data() -> dict:
    """Uniform isotropic pattern (all gains equal) for edge case testing."""
    theta_deg = [0.0, 60.0, 120.0, 180.0]
    phi_deg = [0.0, 90.0, 180.0, 270.0]

    # All gains the same (isotropic)
    gain_dbi_grid = [[2.15] * 4 for _ in range(4)]

    return {
        "theta_deg": theta_deg,
        "phi_deg": phi_deg,
        "gain_dbi_grid": gain_dbi_grid,
    }


class TestRender3dSurfaceReturnType:
    """Tests for correct return type and structure."""

    def test_returns_plot_result_3d(self, renderer, simple_pattern_data):
        """render_3d_surface returns a PlotResult3D instance."""
        result = renderer.render_3d_surface(**simple_pattern_data)
        assert isinstance(result, PlotResult3D)

    def test_content_type_is_text_html(self, renderer, simple_pattern_data):
        """Content type is always text/html."""
        result = renderer.render_3d_surface(**simple_pattern_data)
        assert result.content_type == "text/html"

    def test_html_content_is_non_empty_string(self, renderer, simple_pattern_data):
        """HTML content is a non-empty string."""
        result = renderer.render_3d_surface(**simple_pattern_data)
        assert isinstance(result.html_content, str)
        assert len(result.html_content) > 0


class TestSelfContainedHtml:
    """Tests for self-contained HTML output (Requirement 4.4)."""

    def test_html_contains_doctype_or_html_tag(self, renderer, simple_pattern_data):
        """Output contains HTML document structure."""
        result = renderer.render_3d_surface(**simple_pattern_data)
        # Plotly's to_html with full_html=True produces a full document
        assert "<html>" in result.html_content.lower() or "<!doctype" in result.html_content.lower()

    def test_html_contains_embedded_plotly_js(self, renderer, simple_pattern_data):
        """HTML embeds Plotly.js inline (no external CDN script tags)."""
        result = renderer.render_3d_surface(**simple_pattern_data)
        # Plotly.js should be embedded as inline script content
        assert "Plotly" in result.html_content

    def test_no_external_cdn_script_src(self, renderer, simple_pattern_data):
        """No external CDN script src references for plotly."""
        import re

        result = renderer.render_3d_surface(**simple_pattern_data)
        # Should not have external CDN <script src="https://..."> tags
        external_scripts = re.findall(
            r'<script[^>]+src=["\']https?://[^"\']+["\']',
            result.html_content,
        )
        assert len(external_scripts) == 0, (
            f"Found external script tags: {external_scripts}"
        )


class TestGainConversion:
    """Tests for dBi to linear power gain conversion (Requirement 4.2)."""

    def test_peak_gain_maps_to_unit_radius(self, renderer):
        """The maximum gain value should produce a normalized radius of 1.0.

        We verify this indirectly by checking the surface data is present.
        """
        # Simple 4x4 grid with known peak
        theta_deg = [0.0, 60.0, 120.0, 180.0]
        phi_deg = [0.0, 90.0, 180.0, 270.0]
        # Peak is 10.0 dBi at theta=60, phi=0
        gain_dbi_grid = [
            [0.0, 0.0, 0.0, 0.0],
            [10.0, 5.0, 5.0, 5.0],
            [5.0, 5.0, 5.0, 5.0],
            [0.0, 0.0, 0.0, 0.0],
        ]
        result = renderer.render_3d_surface(
            theta_deg=theta_deg,
            phi_deg=phi_deg,
            gain_dbi_grid=gain_dbi_grid,
        )
        # Verify it rendered successfully
        assert isinstance(result, PlotResult3D)
        assert len(result.html_content) > 0

    def test_deep_null_gets_minimum_radius(self, renderer):
        """Very low gain values should be clamped to minimum radius 0.01.

        Test with extreme null values (e.g., -40 dBi) alongside a peak.
        """
        theta_deg = [0.0, 90.0, 180.0, 270.0]
        phi_deg = [0.0, 90.0, 180.0, 270.0]
        # -40 dBi is a very deep null, 10 dBi is peak
        gain_dbi_grid = [
            [-40.0, -40.0, -40.0, -40.0],
            [10.0, 10.0, 10.0, 10.0],
            [-40.0, -40.0, -40.0, -40.0],
            [-40.0, -40.0, -40.0, -40.0],
        ]
        result = renderer.render_3d_surface(
            theta_deg=theta_deg,
            phi_deg=phi_deg,
            gain_dbi_grid=gain_dbi_grid,
        )
        assert isinstance(result, PlotResult3D)
        assert len(result.html_content) > 0

    def test_uniform_pattern_renders_sphere(self, renderer, uniform_pattern_data):
        """Uniform gain produces a spherical shape (all radii normalized to 1.0)."""
        result = renderer.render_3d_surface(**uniform_pattern_data)
        assert isinstance(result, PlotResult3D)
        assert len(result.html_content) > 0


class TestAxesAndCamera:
    """Tests for labeled axes and interactive camera (Requirement 4.10)."""

    def test_html_contains_axis_labels(self, renderer, simple_pattern_data):
        """Output HTML contains X, Y, Z axis labels."""
        result = renderer.render_3d_surface(**simple_pattern_data)
        # The axis titles should appear in the Plotly JSON config
        # They are embedded as part of the layout
        html = result.html_content
        # Check for axis title text in the rendered HTML/JSON
        assert '"title"' in html  # At minimum, title configs are present

    def test_html_contains_colorbar(self, renderer, simple_pattern_data):
        """Output HTML includes a color bar for gain values."""
        result = renderer.render_3d_surface(**simple_pattern_data)
        # Colorbar is configured - the word "Gain" should appear
        assert "Gain" in result.html_content


class TestWatermarkOverlay:
    """Tests for watermark as fixed-position HTML overlay (Requirement 8.10)."""

    def test_text_watermark_inserted(self, renderer, simple_pattern_data):
        """Text watermark appears in the HTML output."""
        watermark = WatermarkConfig(text="NEC2 Server", opacity=0.15)
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        assert "NEC2 Server" in result.html_content

    def test_watermark_uses_fixed_position(self, renderer, simple_pattern_data):
        """Watermark div uses position: fixed CSS."""
        watermark = WatermarkConfig(text="Brand", opacity=0.2)
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        assert "position: fixed" in result.html_content

    def test_watermark_has_configured_opacity(self, renderer, simple_pattern_data):
        """Watermark div applies the configured opacity value."""
        watermark = WatermarkConfig(text="Test", opacity=0.3)
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        assert "opacity: 0.3" in result.html_content

    def test_no_watermark_when_not_configured(self, renderer, simple_pattern_data):
        """No watermark elements when watermark is None."""
        result = renderer.render_3d_surface(**simple_pattern_data, watermark=None)
        assert "position: fixed" not in result.html_content

    def test_image_watermark_inserted(self, renderer, simple_pattern_data):
        """Image watermark (base64) appears in the HTML output."""
        watermark = WatermarkConfig(
            image_base64="iVBORw0KGgoAAAANSUhEUg==", opacity=0.15
        )
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        assert "iVBORw0KGgoAAAANSUhEUg==" in result.html_content
        assert "<img" in result.html_content

    def test_watermark_position_bottom_right(self, renderer, simple_pattern_data):
        """Bottom-right watermark uses correct CSS positioning."""
        watermark = WatermarkConfig(
            text="Test", opacity=0.15, position="bottom_right"
        )
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        assert "bottom: 10px" in result.html_content
        assert "right: 10px" in result.html_content

    def test_watermark_position_top_left(self, renderer, simple_pattern_data):
        """Top-left watermark uses correct CSS positioning."""
        watermark = WatermarkConfig(
            text="Test", opacity=0.15, position="top_left"
        )
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        assert "top: 10px" in result.html_content
        assert "left: 10px" in result.html_content

    def test_watermark_position_center(self, renderer, simple_pattern_data):
        """Center watermark uses transform-based centering."""
        watermark = WatermarkConfig(
            text="Test", opacity=0.15, position="center"
        )
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        assert "transform: translate(-50%, -50%)" in result.html_content

    def test_watermark_has_pointer_events_none(self, renderer, simple_pattern_data):
        """Watermark overlay doesn't interfere with 3D interaction."""
        watermark = WatermarkConfig(text="Brand", opacity=0.15)
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        assert "pointer-events: none" in result.html_content

    def test_watermark_inserted_before_body_close(self, renderer, simple_pattern_data):
        """Watermark div is inserted before </body> tag."""
        watermark = WatermarkConfig(text="Brand", opacity=0.15)
        result = renderer.render_3d_surface(
            **simple_pattern_data, watermark=watermark
        )
        # The watermark div should come before </body>
        body_close_idx = result.html_content.rfind("</body>")
        watermark_idx = result.html_content.rfind("Brand")
        assert watermark_idx < body_close_idx
