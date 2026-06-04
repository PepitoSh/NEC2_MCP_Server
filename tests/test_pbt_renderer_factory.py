# Feature: analysis-visualization, Property 10: Renderer Factory Correctness
"""Property-based test: get_renderer returns MatplotlibRenderer for 2D types
and PlotlyRenderer for 3d_surface. ValueError for unknown types.

**Validates: Requirements 5.6, 5.10**
"""

import hypothesis.strategies as st
from hypothesis import given, settings
import pytest

from nec2_mcp_server.renderers import get_renderer
from nec2_mcp_server.renderers.protocol import PlotRenderer
from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.plotly_renderer import PlotlyRenderer


# =============================================================================
# Constants
# =============================================================================

REGISTERED_2D_TYPES = ["swr_vs_freq", "smith_chart", "z_vs_freq", "polar", "rectangular"]
REGISTERED_3D_TYPES = ["3d_surface"]
ALL_REGISTERED_TYPES = REGISTERED_2D_TYPES + REGISTERED_3D_TYPES


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(plot_type=st.sampled_from(REGISTERED_2D_TYPES))
def test_2d_types_return_matplotlib_renderer(plot_type):
    """Property: get_renderer for 2D plot types returns MatplotlibRenderer.

    **Validates: Requirements 5.6, 5.10**
    """
    renderer = get_renderer(plot_type)
    assert isinstance(renderer, MatplotlibRenderer), (
        f"Expected MatplotlibRenderer for '{plot_type}', got {type(renderer).__name__}"
    )


@settings(max_examples=50)
@given(plot_type=st.sampled_from(REGISTERED_3D_TYPES))
def test_3d_types_return_plotly_renderer(plot_type):
    """Property: get_renderer("3d_surface") returns PlotlyRenderer.

    **Validates: Requirements 5.6, 5.10**
    """
    renderer = get_renderer(plot_type)
    assert isinstance(renderer, PlotlyRenderer), (
        f"Expected PlotlyRenderer for '{plot_type}', got {type(renderer).__name__}"
    )


@settings(max_examples=50)
@given(plot_type=st.sampled_from(ALL_REGISTERED_TYPES))
def test_all_registered_types_return_plot_renderer(plot_type):
    """Property: All registered plot types return a PlotRenderer instance.

    **Validates: Requirements 5.6, 5.10**
    """
    renderer = get_renderer(plot_type)
    assert isinstance(renderer, PlotRenderer), (
        f"Expected PlotRenderer instance for '{plot_type}', got {type(renderer).__name__}"
    )


@settings(max_examples=50)
@given(
    unknown_type=st.text(
        alphabet=st.characters(whitelist_categories=("L", "N")),
        min_size=1,
        max_size=20,
    ).filter(lambda s: s not in ALL_REGISTERED_TYPES)
)
def test_unknown_types_raise_value_error(unknown_type):
    """Property: get_renderer("unknown") raises ValueError.

    **Validates: Requirements 5.6, 5.10**
    """
    with pytest.raises(ValueError):
        get_renderer(unknown_type)
