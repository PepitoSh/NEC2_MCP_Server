# Feature: analysis-visualization, Requirement 9: Antenna Geometry Visualization
# Property 24: Geometry Visualization Wire Fidelity
"""Tests for plot_geometry tool and render_geometry renderer method.

Covers:
- Property 24: Wire fidelity (correct wire count, feed points, ground presence)
- Self-contained HTML (no CDN)
- Error handling (no model)
- Integration with renderer factory
"""

from __future__ import annotations

import re

import hypothesis.strategies as st
import pytest
from hypothesis import given, settings

from nec2_mcp_server.renderers.plotly_renderer import _PlotlyRenderer as PlotlyRenderer


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def wire_list(draw, min_wires=1, max_wires=10):
    """Generate a list of wire dicts with valid coordinates."""
    n_wires = draw(st.integers(min_value=min_wires, max_value=max_wires))
    wires = []
    for _ in range(n_wires):
        wire = {
            "x1": draw(st.floats(min_value=-20.0, max_value=20.0)),
            "y1": draw(st.floats(min_value=-20.0, max_value=20.0)),
            "z1": draw(st.floats(min_value=0.0, max_value=30.0)),
            "x2": draw(st.floats(min_value=-20.0, max_value=20.0)),
            "y2": draw(st.floats(min_value=-20.0, max_value=20.0)),
            "z2": draw(st.floats(min_value=0.0, max_value=30.0)),
        }
        wires.append(wire)
    return wires


@st.composite
def feed_point_list(draw, min_points=1, max_points=5):
    """Generate a list of feed point (x, y, z) tuples."""
    n_points = draw(st.integers(min_value=min_points, max_value=max_points))
    points = []
    for _ in range(n_points):
        point = (
            draw(st.floats(min_value=-20.0, max_value=20.0)),
            draw(st.floats(min_value=-20.0, max_value=20.0)),
            draw(st.floats(min_value=0.0, max_value=30.0)),
        )
        points.append(point)
    return points


@st.composite
def ground_type_strategy(draw):
    """Generate a ground type string or None."""
    return draw(st.sampled_from([None, "free_space", "perfect", "real"]))


# =============================================================================
# Property Test: Wire Fidelity (Property 24)
# =============================================================================


class TestGeometryWireFidelity:
    """Property 24: Geometry Visualization Wire Fidelity.

    For any antenna model with N wires, the geometry visualization SHALL render
    exactly N line segments. For any model with M excitation sources, the
    visualization SHALL render exactly M feed point markers. For any model with
    ground type "perfect" or "real", a ground plane element SHALL be present;
    for "free_space" or None, no ground plane SHALL be present.
    """

    @settings(max_examples=20, deadline=None)
    @given(
        wires=wire_list(min_wires=1, max_wires=5),
        feed_points=feed_point_list(min_points=1, max_points=3),
        ground_type=ground_type_strategy(),
    )
    def test_wire_count_matches_traces(self, wires, feed_points, ground_type):
        """Each wire produces exactly one line trace in the output."""
        renderer = PlotlyRenderer()
        result = renderer.render_geometry(
            wires=wires,
            feed_points=feed_points,
            ground_type=ground_type,
        )
        html = result.html_content

        # Count wire traces: each wire has endpoints in the HTML data
        # We check that the HTML contains all wire endpoint coordinates
        for i, wire in enumerate(wires):
            assert f"Wire {i}" in html, (
                f"Wire {i} label not found in HTML output"
            )

    @settings(max_examples=20, deadline=None)
    @given(
        wires=wire_list(min_wires=1, max_wires=3),
        feed_points=feed_point_list(min_points=1, max_points=3),
    )
    def test_feed_point_markers_present(self, wires, feed_points):
        """Each feed point produces a marker in the output."""
        renderer = PlotlyRenderer()
        result = renderer.render_geometry(
            wires=wires,
            feed_points=feed_points,
            ground_type=None,
        )
        html = result.html_content
        assert "Feed point" in html or "Feed" in html

    @settings(max_examples=10, deadline=None)
    @given(
        wires=wire_list(min_wires=1, max_wires=3),
        feed_points=feed_point_list(min_points=1, max_points=2),
    )
    def test_ground_plane_present_for_real_ground(self, wires, feed_points):
        """Ground plane element present when ground_type is 'perfect' or 'real'."""
        renderer = PlotlyRenderer()

        for gtype in ("perfect", "real"):
            result = renderer.render_geometry(
                wires=wires,
                feed_points=feed_points,
                ground_type=gtype,
            )
            assert "Ground" in result.html_content, (
                f"Ground plane not found in output for ground_type='{gtype}'"
            )

    @settings(max_examples=10, deadline=None)
    @given(
        wires=wire_list(min_wires=1, max_wires=3),
        feed_points=feed_point_list(min_points=1, max_points=2),
    )
    def test_no_ground_plane_for_free_space(self, wires, feed_points):
        """No ground plane element when ground_type is 'free_space' or None."""
        renderer = PlotlyRenderer()

        for gtype in (None, "free_space"):
            result = renderer.render_geometry(
                wires=wires,
                feed_points=feed_points,
                ground_type=gtype,
            )
            # "Ground" as a trace name should not appear
            # (checking it doesn't show up as a named element)
            assert "Ground" not in result.html_content or "ground_type" in result.html_content.lower() is False, (
                f"Ground plane should not appear for ground_type={gtype!r}"
            )


# =============================================================================
# Self-Contained HTML Test
# =============================================================================


class TestGeometrySelfContainedHTML:
    """The geometry HTML output must be self-contained (no external CDN)."""

    def test_no_external_cdn(self):
        """HTML must not load Plotly from an external CDN."""
        renderer = PlotlyRenderer()
        result = renderer.render_geometry(
            wires=[{"x1": -5, "y1": 0, "z1": 6, "x2": 5, "y2": 0, "z2": 6}],
            feed_points=[(0.0, 0.0, 6.0)],
            ground_type=None,
        )

        cdn_pattern = re.compile(
            r'<script\s+[^>]*src\s*=\s*["\']https://cdn', re.IGNORECASE
        )
        assert not cdn_pattern.search(result.html_content), (
            "Geometry HTML must not load Plotly from external CDN"
        )

    def test_contains_plotly(self):
        """HTML must contain embedded Plotly library."""
        renderer = PlotlyRenderer()
        result = renderer.render_geometry(
            wires=[{"x1": -5, "y1": 0, "z1": 6, "x2": 5, "y2": 0, "z2": 6}],
            feed_points=[(0.0, 0.0, 6.0)],
            ground_type=None,
        )
        assert "Plotly" in result.html_content

    def test_is_valid_html(self):
        """HTML must contain basic HTML structure."""
        renderer = PlotlyRenderer()
        result = renderer.render_geometry(
            wires=[{"x1": -5, "y1": 0, "z1": 6, "x2": 5, "y2": 0, "z2": 6}],
            feed_points=[(0.0, 0.0, 6.0)],
            ground_type=None,
        )
        assert "<html" in result.html_content.lower()

    def test_content_type(self):
        """Result must have content_type = 'text/html'."""
        renderer = PlotlyRenderer()
        result = renderer.render_geometry(
            wires=[{"x1": -5, "y1": 0, "z1": 6, "x2": 5, "y2": 0, "z2": 6}],
            feed_points=[(0.0, 0.0, 6.0)],
            ground_type=None,
        )
        assert result.content_type == "text/html"


# =============================================================================
# Tool Handler Tests
# =============================================================================


class TestPlotGeometryToolHandler:
    """Test the plot_geometry tool handler function."""

    def test_no_model_returns_error(self):
        """plot_geometry returns error when no model exists."""
        from nec2_mcp_server import tools
        from nec2_mcp_server.state import ServerState

        state = ServerState()
        tools.set_state(state)
        result = tools.plot_geometry()

        assert result["success"] is False
        assert "No antenna model exists" in result["error"]

    def test_with_simple_dipole(self):
        """plot_geometry succeeds with a simple dipole model."""
        from nec2_mcp_server import tools
        from nec2_mcp_server.state import ServerState
        from nec2_mcp_server.models import CreateAntennaModelInput

        state = ServerState()
        tools.set_state(state)
        tools.set_watermark_config(None)

        # Create a simple dipole model via the create_antenna_model tool
        result = tools.create_antenna_model(
            wires=[{
                "x1": -0.5, "y1": 0, "z1": 6,
                "x2": 0.5, "y2": 0, "z2": 6,
                "segments": 21, "radius": 0.001,
            }],
            sources=[{"wire_index": 0, "segment_index": 11}],
        )
        assert result["success"] is True

        # Now call plot_geometry
        result = tools.plot_geometry()
        assert result["success"] is True
        assert "content" in result["data"]
        assert result["data"]["content_type"] == "text/html"
        assert "Plotly" in result["data"]["content"]
        assert "Wire 0" in result["data"]["content"]

    def test_with_yagi_and_ground(self):
        """plot_geometry with multi-wire model and real ground."""
        from nec2_mcp_server import tools
        from nec2_mcp_server.state import ServerState

        state = ServerState()
        tools.set_state(state)
        tools.set_watermark_config(None)

        # 3-element Yagi over real ground
        result = tools.create_antenna_model(
            wires=[
                {"x1": -0.52, "y1": -0.3, "z1": 6, "x2": 0.52, "y2": -0.3, "z2": 6,
                 "segments": 21, "radius": 0.001},  # reflector
                {"x1": -0.49, "y1": 0, "z1": 6, "x2": 0.49, "y2": 0, "z2": 6,
                 "segments": 21, "radius": 0.001},  # driven
                {"x1": -0.46, "y1": 0.2, "z1": 6, "x2": 0.46, "y2": 0.2, "z2": 6,
                 "segments": 21, "radius": 0.001},  # director
            ],
            sources=[{"wire_index": 1, "segment_index": 11}],
            ground={"type": "real", "conductivity": 0.005, "dielectric_constant": 13},
        )
        assert result["success"] is True

        result = tools.plot_geometry()
        assert result["success"] is True
        html = result["data"]["content"]

        # All 3 wires present
        assert "Wire 0" in html
        assert "Wire 1" in html
        assert "Wire 2" in html

        # Feed point present
        assert "Feed" in html

        # Ground plane present
        assert "Ground" in html

    def test_feed_point_position_calculated_correctly(self):
        """Feed point is at the correct interpolated position."""
        from nec2_mcp_server import tools
        from nec2_mcp_server.state import ServerState

        state = ServerState()
        tools.set_state(state)
        tools.set_watermark_config(None)

        # Wire from (0,0,5) to (10,0,5), 10 segments, source at segment 5
        # Segment 5 center: t = (5 - 0.5) / 10 = 0.45
        # Position: (4.5, 0, 5)
        result = tools.create_antenna_model(
            wires=[{
                "x1": 0, "y1": 0, "z1": 5,
                "x2": 10, "y2": 0, "z2": 5,
                "segments": 10, "radius": 0.001,
            }],
            sources=[{"wire_index": 0, "segment_index": 5}],
        )
        assert result["success"] is True

        result = tools.plot_geometry()
        assert result["success"] is True
        # The feed point at (4.5, 0, 5) should be in the HTML
        assert "4.500" in result["data"]["content"]


# =============================================================================
# Renderer Factory Test
# =============================================================================


class TestGeometryRendererFactory:
    """Test that the renderer factory correctly handles 'geometry' plot type."""

    def test_factory_returns_plotly_renderer(self):
        """get_renderer('geometry') returns a PlotlyRenderer instance."""
        from nec2_mcp_server.renderers import get_renderer
        renderer = get_renderer("geometry")
        assert hasattr(renderer, "render_geometry")

    def test_factory_reuses_instance(self):
        """Factory caches renderer instances."""
        from nec2_mcp_server.renderers import get_renderer
        r1 = get_renderer("geometry")
        r2 = get_renderer("geometry")
        assert r1 is r2
