# Feature: analysis-visualization, Property 8: Self-Contained 3D HTML
"""Property-based test: The 3D HTML output does NOT contain any external CDN URLs,
DOES contain "Plotly" (embedded library), and is valid HTML (contains <html or <div).

**Validates: Requirements 4.4**
"""

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.renderers.plotly_renderer import PlotlyRenderer


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def valid_3d_grid_data(draw):
    """Generate valid theta, phi, and gain grid data for 3D rendering.

    Produces a grid with at least 4x4 points with realistic gain values.
    """
    n_theta = draw(st.integers(min_value=4, max_value=8))
    n_phi = draw(st.integers(min_value=4, max_value=8))

    # Generate sorted unique theta values (elevation 0-180)
    theta_deg = sorted(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=180.0),
                min_size=n_theta,
                max_size=n_theta,
                unique=True,
            )
        )
    )

    # Generate sorted unique phi values (azimuth 0-360)
    phi_deg = sorted(
        draw(
            st.lists(
                st.floats(min_value=0.0, max_value=360.0),
                min_size=n_phi,
                max_size=n_phi,
                unique=True,
            )
        )
    )

    # Generate gain grid [n_theta][n_phi] with realistic dBi values
    gain_dbi_grid = []
    for _ in range(n_theta):
        row = draw(
            st.lists(
                st.floats(min_value=-30.0, max_value=15.0),
                min_size=n_phi,
                max_size=n_phi,
            )
        )
        gain_dbi_grid.append(row)

    return theta_deg, phi_deg, gain_dbi_grid


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=10, deadline=None)
@given(grid_data=valid_3d_grid_data())
def test_3d_html_self_contained(grid_data):
    """Property: 3D HTML output does NOT load Plotly from an external CDN
    (no <script src="https://cdn...">), DOES contain inline Plotly code
    (embedded library), and is valid HTML (contains <html or <div).

    **Validates: Requirements 4.4**
    """
    import re

    theta_deg, phi_deg, gain_dbi_grid = grid_data

    renderer = PlotlyRenderer()
    result = renderer.render_3d_surface(
        theta_deg=theta_deg,
        phi_deg=phi_deg,
        gain_dbi_grid=gain_dbi_grid,
    )

    # Must not load Plotly from external CDN via script src tag
    # The key requirement is that the library is EMBEDDED, not loaded externally
    cdn_script_pattern = re.compile(
        r'<script\s+[^>]*src\s*=\s*["\']https://cdn', re.IGNORECASE
    )
    assert not cdn_script_pattern.search(result.html_content), (
        "3D HTML output must not load Plotly from external CDN via <script src=...>"
    )

    # Must contain embedded Plotly library (inline JS code)
    assert "Plotly" in result.html_content, (
        "3D HTML output must contain embedded Plotly library"
    )

    # Must be valid HTML
    has_html_tag = "<html" in result.html_content.lower()
    has_div_tag = "<div" in result.html_content.lower()
    assert has_html_tag or has_div_tag, (
        "3D HTML output must contain <html or <div tag"
    )
