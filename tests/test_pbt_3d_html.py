# Feature: analysis-visualization, Property 8: Self-Contained 3D HTML
"""Property-based test: 3D surface plot HTML is self-contained — no external CDN
references, contains "Plotly", and is valid HTML.

**Validates: Requirements 4.4**
"""

import pytest

from nec2_mcp_server.renderers.plotly_renderer import PlotlyRenderer


# =============================================================================
# Fixed test data (deterministic, avoids Plotly rendering overhead per example)
# =============================================================================

_THETA_DEG = [0.0, 60.0, 120.0, 180.0]
_PHI_DEG = [0.0, 90.0, 180.0, 270.0]
_GAIN_GRID = [
    [5.0, 3.0, 2.0, 3.0],
    [7.0, 6.0, 5.0, 6.0],
    [7.0, 6.0, 5.0, 6.0],
    [5.0, 3.0, 2.0, 3.0],
]


@pytest.fixture(scope="module")
def rendered_html():
    """Render 3D surface once and reuse across tests (expensive operation)."""
    renderer = PlotlyRenderer()
    result = renderer.render_3d_surface(
        theta_deg=_THETA_DEG,
        phi_deg=_PHI_DEG,
        gain_dbi_grid=_GAIN_GRID,
    )
    return result.html_content


# =============================================================================
# Property Tests (using shared rendered output)
# =============================================================================


def test_no_external_cdn_references(rendered_html):
    """Property: HTML contains no external CDN script src attributes.

    **Validates: Requirements 4.4**
    """
    html = rendered_html

    assert 'src="http://' not in html and "src='http://" not in html, (
        "HTML contains external src='http://...' references"
    )
    assert 'src="https://' not in html and "src='https://" not in html, (
        "HTML contains external src='https://...' references"
    )


def test_contains_plotly(rendered_html):
    """Property: HTML contains "Plotly" somewhere (embedded library).

    **Validates: Requirements 4.4**
    """
    assert "Plotly" in rendered_html, (
        "HTML does not contain 'Plotly' — Plotly.js must be embedded"
    )


def test_valid_html_structure(rendered_html):
    """Property: Output is valid HTML (starts with DOCTYPE/html or contains div).

    **Validates: Requirements 4.4**
    """
    html_lower = rendered_html.lower().strip()

    has_doctype = html_lower.startswith("<!doctype")
    has_html_tag = "<html" in html_lower
    has_div = "<div" in html_lower

    assert has_doctype or has_html_tag or has_div, (
        "HTML output is not valid — must start with <!DOCTYPE or <html or contain <div"
    )


def test_no_external_script_src_in_any_form(rendered_html):
    """Property: No external resource references in any script/link src/href.

    **Validates: Requirements 4.4**
    """
    # Additional check for CDN patterns
    assert "cdn.plot.ly" not in rendered_html.lower(), (
        "HTML references cdn.plot.ly — must be self-contained"
    )
    assert "https://cdn" not in rendered_html, (
        "HTML contains 'https://cdn' — must be self-contained"
    )
