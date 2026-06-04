"""Renderer package for NEC2 MCP Server plot generation.

Provides the PlotRenderer protocol, concrete renderer implementations,
and a factory for obtaining renderer instances by plot type.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .protocol import PlotRenderer, PlotResult2D, PlotResult3D
from .watermark import WatermarkConfig

if TYPE_CHECKING:
    pass

# Registry: plot_type -> renderer class
_RENDERER_MAP: dict[str, type] = {}
_instances: dict[str, PlotRenderer] = {}


def register_renderer(plot_type: str, renderer_class: type) -> None:
    """Register a renderer class for a plot type.

    Args:
        plot_type: The plot type string (e.g., "swr_vs_freq", "3d_surface").
        renderer_class: The class to instantiate for this plot type.
    """
    _RENDERER_MAP[plot_type] = renderer_class


def get_renderer(plot_type: str) -> PlotRenderer:
    """Obtain a renderer instance for the given plot type.

    Renderer instances are cached (stateless, so sharing is safe).

    Args:
        plot_type: The plot type string to look up.

    Returns:
        A PlotRenderer instance for the requested plot type.

    Raises:
        ValueError: If no renderer is registered for the plot type.
    """
    if plot_type not in _RENDERER_MAP:
        raise ValueError(f"No renderer registered for plot type: {plot_type}")
    if plot_type not in _instances:
        _instances[plot_type] = _RENDERER_MAP[plot_type]()
    return _instances[plot_type]


def _register_defaults() -> None:
    """Register the default renderer classes for all known plot types.

    Uses lazy imports to avoid importing matplotlib/plotly at module load
    time if the renderers aren't actually used.
    """
    from .matplotlib_renderer import MatplotlibRenderer
    from .plotly_renderer import PlotlyRenderer

    for plot_type in ("swr_vs_freq", "smith_chart", "z_vs_freq", "polar", "rectangular"):
        register_renderer(plot_type, MatplotlibRenderer)
    register_renderer("3d_surface", PlotlyRenderer)


_register_defaults()

__all__ = [
    "PlotRenderer",
    "PlotResult2D",
    "PlotResult3D",
    "WatermarkConfig",
    "register_renderer",
    "get_renderer",
]
