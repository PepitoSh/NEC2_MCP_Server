"""Plotly-based renderer for 3D surface plots.

Implements the PlotRenderer protocol for 3D radiation pattern surface
visualization. Produces self-contained HTML with embedded Plotly.js
(no external CDN dependencies).

Requirements: 4.1, 4.2, 4.3, 4.4, 4.10, 5.5, 8.10
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio

from .protocol import PlotResult2D, PlotResult3D
from .watermark import WatermarkConfig


class PlotlyRenderer:
    """Concrete renderer using Plotly for 3D surface plots.

    Implements the PlotRenderer protocol. Stateless — each method call
    produces output from input data alone.
    """

    def render_swr_plot(
        self,
        frequencies_mhz: list[float],
        swr_values: list[float],
        min_swr_freq: float,
        bandwidth_edges: Optional[tuple[float, float]],
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Not supported by PlotlyRenderer — use MatplotlibRenderer for 2D."""
        raise NotImplementedError(
            "PlotlyRenderer does not support 2D SWR plot rendering"
        )

    def render_smith_chart(
        self,
        frequencies_mhz: list[float],
        resistances: list[float],
        reactances: list[float],
        reference_impedance: float,
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Not supported by PlotlyRenderer — use MatplotlibRenderer for 2D."""
        raise NotImplementedError(
            "PlotlyRenderer does not support 2D Smith chart rendering"
        )

    def render_impedance_plot(
        self,
        frequencies_mhz: list[float],
        resistances: list[float],
        reactances: list[float],
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Not supported by PlotlyRenderer — use MatplotlibRenderer for 2D."""
        raise NotImplementedError(
            "PlotlyRenderer does not support 2D impedance plot rendering"
        )

    def render_polar_pattern(
        self,
        angles_deg: list[float],
        gains_dbi: list[float],
        plane_label: str,
        second_trace: Optional[tuple[list[float], list[float], str]],
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Not supported by PlotlyRenderer — use MatplotlibRenderer for 2D."""
        raise NotImplementedError(
            "PlotlyRenderer does not support 2D polar pattern rendering"
        )

    def render_rectangular_pattern(
        self,
        angles_deg: list[float],
        gains_dbi: list[float],
        plane_label: str,
        second_trace: Optional[tuple[list[float], list[float], str]],
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Not supported by PlotlyRenderer — use MatplotlibRenderer for 2D."""
        raise NotImplementedError(
            "PlotlyRenderer does not support 2D rectangular pattern rendering"
        )

    def render_3d_surface(
        self,
        theta_deg: list[float],
        phi_deg: list[float],
        gain_dbi_grid: list[list[float]],
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult3D:
        """Render a 3D radiation pattern surface plot.

        Converts gain in dBi to linear power gain, normalizes to peak,
        maps to Cartesian coordinates, and produces self-contained HTML.

        Args:
            theta_deg: Sorted unique theta (elevation) angles in degrees.
            phi_deg: Sorted unique phi (azimuth) angles in degrees.
            gain_dbi_grid: 2D grid of gain values [theta_idx][phi_idx] in dBi.
            watermark: Optional watermark configuration.

        Returns:
            PlotResult3D with self-contained HTML content.
        """
        # Convert to numpy arrays for vectorized math
        theta_rad = np.radians(np.array(theta_deg))
        phi_rad = np.radians(np.array(phi_deg))
        gain_dbi = np.array(gain_dbi_grid, dtype=np.float64)

        # Convert dBi to linear power gain: 10^(gain_dbi / 10)
        linear_gain = np.power(10.0, gain_dbi / 10.0)

        # Normalize to peak (max radius = 1.0)
        max_linear = np.max(linear_gain)
        if max_linear > 0:
            r = linear_gain / max_linear
        else:
            r = np.ones_like(linear_gain)

        # Clamp minimum radius to 0.01 for deep nulls
        r = np.maximum(r, 0.01)

        # Create meshgrid for theta and phi
        # theta_rad is [n_theta], phi_rad is [n_phi]
        # gain_dbi_grid is [n_theta][n_phi]
        phi_grid, theta_grid = np.meshgrid(phi_rad, theta_rad)

        # Convert spherical (theta, phi, r) to Cartesian (x, y, z)
        # Using physics convention: theta = polar angle from z-axis
        x = r * np.sin(theta_grid) * np.cos(phi_grid)
        y = r * np.sin(theta_grid) * np.sin(phi_grid)
        z = r * np.cos(theta_grid)

        # Create 3D surface plot colored by gain in dBi
        fig = go.Figure(
            data=[
                go.Surface(
                    x=x,
                    y=y,
                    z=z,
                    surfacecolor=gain_dbi,
                    colorscale="Jet",
                    colorbar=dict(
                        title=dict(text="Gain (dBi)"),
                        thickness=20,
                        len=0.75,
                    ),
                    showscale=True,
                )
            ]
        )

        # Configure layout with labeled axes and interactive camera
        fig.update_layout(
            title="3D Radiation Pattern",
            scene=dict(
                xaxis=dict(title="X"),
                yaxis=dict(title="Y"),
                zaxis=dict(title="Z"),
                aspectmode="data",
                camera=dict(
                    eye=dict(x=1.5, y=1.5, z=1.0),
                ),
            ),
            margin=dict(l=0, r=0, t=40, b=0),
        )

        # Generate self-contained HTML with embedded Plotly.js
        html_content = pio.to_html(
            fig,
            include_plotlyjs=True,
            full_html=True,
        )

        # Apply watermark as fixed-position HTML overlay if configured
        if watermark is not None:
            html_content = self._apply_watermark_overlay(
                html_content, watermark
            )

        return PlotResult3D(
            html_content=html_content,
            content_type="text/html",
        )

    def _apply_watermark_overlay(
        self, html_content: str, watermark: WatermarkConfig
    ) -> str:
        """Insert a fixed-position watermark overlay into the HTML document.

        The watermark is rendered as a fixed-position div element overlaying
        the plot, not as part of the 3D scene (per Requirement 8.10).

        Args:
            html_content: The full HTML string from Plotly.
            watermark: The watermark configuration.

        Returns:
            Modified HTML with watermark overlay inserted before </body>.
        """
        # Determine CSS position based on watermark.position
        position_css = self._get_position_css(watermark.position)

        # Build the watermark element content
        if watermark.text is not None:
            # Text watermark
            watermark_inner = (
                f'<span style="'
                f"font-family: Arial, sans-serif; "
                f"font-size: 14px; "
                f"color: gray; "
                f"pointer-events: none; "
                f'">{watermark.text}</span>'
            )
        else:
            # Image watermark (base64-encoded)
            watermark_inner = (
                f'<img src="data:image/png;base64,{watermark.image_base64}" '
                f'style="max-width: 100px; max-height: 100px; '
                f'pointer-events: none;" />'
            )

        # Build the fixed-position overlay div
        overlay_html = (
            f'<div style="'
            f"position: fixed; "
            f"{position_css} "
            f"opacity: {watermark.opacity}; "
            f"z-index: 9999; "
            f"pointer-events: none; "
            f"padding: 10px; "
            f'">{watermark_inner}</div>'
        )

        # Insert before </body>
        if "</body>" in html_content:
            html_content = html_content.replace(
                "</body>", f"{overlay_html}</body>"
            )
        else:
            # Fallback: append at end
            html_content += overlay_html

        return html_content

    @staticmethod
    def _get_position_css(position: str) -> str:
        """Map watermark position enum to CSS positioning properties.

        Args:
            position: One of the allowed position strings.

        Returns:
            CSS property string for positioning.
        """
        position_map = {
            "bottom_right": "bottom: 10px; right: 10px;",
            "bottom_left": "bottom: 10px; left: 10px;",
            "top_right": "top: 10px; right: 10px;",
            "top_left": "top: 10px; left: 10px;",
            "center": (
                "top: 50%; left: 50%; "
                "transform: translate(-50%, -50%);"
            ),
        }
        return position_map.get(position, "bottom: 10px; right: 10px;")
