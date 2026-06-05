"""Renderer package for NEC2 MCP Server plot generation.

Provides the PlotRenderer protocol, concrete renderer implementations,
and a factory for obtaining renderer instances by plot type.

Renderer imports are lazy: matplotlib and plotly are not imported until
the first plot is actually requested. This keeps server startup fast
for consumers that only use core simulation tools.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .protocol import PlotRenderer, PlotResult2D, PlotResult3D
from .watermark import WatermarkConfig

if TYPE_CHECKING:
    pass

# Registry: plot_type -> module path and class name (lazy loading)
_RENDERER_PATHS: dict[str, tuple[str, str]] = {}
# Cache: plot_type -> instantiated renderer
_instances: dict[str, PlotRenderer] = {}


def register_renderer(plot_type: str, module_path: str, class_name: str) -> None:
    """Register a renderer class for a plot type using lazy module references.

    The renderer module is not imported until get_renderer() is called for
    this plot type, keeping matplotlib/plotly out of the import path at
    module load time.

    Args:
        plot_type: The plot type string (e.g., "swr_vs_freq", "3d_surface").
        module_path: Dotted module path relative to this package (e.g.,
            "nec2_mcp_server.renderers.matplotlib_renderer").
        class_name: The class name within the module.
    """
    _RENDERER_PATHS[plot_type] = (module_path, class_name)


def get_renderer(plot_type: str) -> PlotRenderer:
    """Obtain a renderer instance for the given plot type.

    Renderer instances are cached (stateless, so sharing is safe).
    The renderer module is imported on first access, not at package import.

    Args:
        plot_type: The plot type string to look up.

    Returns:
        A PlotRenderer instance for the requested plot type.

    Raises:
        ValueError: If no renderer is registered for the plot type.
    """
    if plot_type not in _RENDERER_PATHS:
        raise ValueError(f"No renderer registered for plot type: {plot_type}")
    if plot_type not in _instances:
        module_path, class_name = _RENDERER_PATHS[plot_type]
        import importlib
        module = importlib.import_module(module_path)
        renderer_class = getattr(module, class_name)
        _instances[plot_type] = renderer_class()
    return _instances[plot_type]


def _register_defaults() -> None:
    """Register the default renderer classes for all known plot types.

    Uses string references so that matplotlib and plotly are NOT imported
    at package load time. They are loaded lazily on first use.
    """
    _mpl_module = "nec2_mcp_server.renderers.matplotlib_renderer"
    _mpl_class = "_MatplotlibRenderer"
    _plotly_module = "nec2_mcp_server.renderers.plotly_renderer"
    _plotly_class = "_PlotlyRenderer"

    for plot_type in ("swr_vs_freq", "smith_chart", "z_vs_freq", "polar", "rectangular"):
        register_renderer(plot_type, _mpl_module, _mpl_class)
    register_renderer("3d_surface", _plotly_module, _plotly_class)
    register_renderer("geometry", _plotly_module, _plotly_class)


_register_defaults()

__all__ = [
    "PlotRenderer",
    "PlotResult2D",
    "PlotResult3D",
    "WatermarkConfig",
    "register_renderer",
    "get_renderer",
]
