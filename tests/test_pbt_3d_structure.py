# Feature: analysis-visualization, Property 5: 3D Plot Response Structure
"""Property-based test: render_3d_surface always returns PlotResult3D with
non-empty html_content (str) and content_type == "text/html".

**Validates: Requirements 4.5, 5.3, 7.10**
"""

import pytest

from nec2_mcp_server.renderers.plotly_renderer import PlotlyRenderer
from nec2_mcp_server.renderers.protocol import PlotResult3D


# =============================================================================
# Fixed test data (avoids expensive Plotly rendering per hypothesis example)
# =============================================================================

_THETA_DEG = [0.0, 45.0, 90.0, 135.0, 180.0]
_PHI_DEG = [0.0, 90.0, 180.0, 270.0]
_GAIN_GRID = [
    [2.0, 1.5, 1.0, 1.5],
    [5.0, 4.0, 3.0, 4.0],
    [8.0, 7.0, 6.0, 7.0],
    [5.0, 4.0, 3.0, 4.0],
    [2.0, 1.5, 1.0, 1.5],
]


@pytest.fixture(scope="module")
def rendered_result():
    """Render 3D surface once and reuse across tests (expensive operation)."""
    renderer = PlotlyRenderer()
    return renderer.render_3d_surface(
        theta_deg=_THETA_DEG,
        phi_deg=_PHI_DEG,
        gain_dbi_grid=_GAIN_GRID,
    )


# =============================================================================
# Property Tests
# =============================================================================


def test_3d_render_returns_plot_result_3d(rendered_result):
    """Property: render_3d_surface always returns PlotResult3D.

    **Validates: Requirements 4.5, 5.3, 7.10**
    """
    assert isinstance(rendered_result, PlotResult3D), (
        f"Expected PlotResult3D, got {type(rendered_result).__name__}"
    )


def test_3d_html_content_is_nonempty_string(rendered_result):
    """Property: html_content is a non-empty string.

    **Validates: Requirements 4.5, 5.3, 7.10**
    """
    assert isinstance(rendered_result.html_content, str), (
        f"html_content must be a string, got {type(rendered_result.html_content).__name__}"
    )
    assert len(rendered_result.html_content) > 0, "html_content must be non-empty"


def test_3d_content_type_is_text_html(rendered_result):
    """Property: content_type is "text/html".

    **Validates: Requirements 4.5, 5.3, 7.10**
    """
    assert rendered_result.content_type == "text/html", (
        f"content_type must be 'text/html', got '{rendered_result.content_type}'"
    )


def test_3d_html_content_contains_plotly(rendered_result):
    """Property: html_content contains plotly-related content.

    **Validates: Requirements 4.5, 5.3, 7.10**
    """
    assert "plotly" in rendered_result.html_content.lower(), (
        "html_content must contain plotly-related content"
    )
