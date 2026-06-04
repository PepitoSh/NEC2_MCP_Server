# Feature: analysis-visualization, Property 23: 3D Watermark as Fixed Overlay
"""Property-based test: When watermark is configured, 3D HTML output contains
the watermark text in a fixed-position div. When watermark is None, no such
overlay exists.

**Validates: Requirements 8.10**
"""

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.renderers.plotly_renderer import PlotlyRenderer
from nec2_mcp_server.renderers.watermark import WatermarkConfig


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def valid_3d_grid_data(draw):
    """Generate valid theta, phi, and gain grid data for 3D rendering."""
    n_theta = draw(st.integers(min_value=4, max_value=6))
    n_phi = draw(st.integers(min_value=4, max_value=6))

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


@st.composite
def watermark_text(draw):
    """Generate a watermark text string."""
    return draw(
        st.text(
            alphabet=st.characters(whitelist_categories=("L", "N")),
            min_size=3,
            max_size=20,
        ).filter(lambda s: len(s.strip()) > 0)
    )


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=5, deadline=None)
@given(grid_data=valid_3d_grid_data(), wm_text=watermark_text())
def test_3d_watermark_present_as_fixed_overlay(grid_data, wm_text):
    """Property: When watermark is configured, 3D HTML output contains the
    watermark text in a fixed-position div.

    **Validates: Requirements 8.10**
    """
    theta_deg, phi_deg, gain_dbi_grid = grid_data

    watermark = WatermarkConfig(text=wm_text)

    renderer = PlotlyRenderer()
    result = renderer.render_3d_surface(
        theta_deg=theta_deg,
        phi_deg=phi_deg,
        gain_dbi_grid=gain_dbi_grid,
        watermark=watermark,
    )

    # The watermark text should appear in the HTML
    assert wm_text in result.html_content, (
        f"Watermark text '{wm_text}' not found in 3D HTML output"
    )

    # It should be in a fixed-position div
    assert "position: fixed" in result.html_content, (
        "Watermark should be rendered in a fixed-position div"
    )


@settings(max_examples=5, deadline=None)
@given(grid_data=valid_3d_grid_data())
def test_3d_no_watermark_overlay_when_none(grid_data):
    """Property: When watermark is None, no fixed-position overlay exists.

    **Validates: Requirements 8.10**
    """
    theta_deg, phi_deg, gain_dbi_grid = grid_data

    renderer = PlotlyRenderer()
    result = renderer.render_3d_surface(
        theta_deg=theta_deg,
        phi_deg=phi_deg,
        gain_dbi_grid=gain_dbi_grid,
        watermark=None,
    )

    # No fixed-position watermark overlay should be present
    assert "position: fixed" not in result.html_content, (
        "No fixed-position overlay should exist when watermark is None"
    )
