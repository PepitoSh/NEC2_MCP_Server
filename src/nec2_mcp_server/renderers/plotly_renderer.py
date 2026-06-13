"""Plotly-based renderer for 3D surface plots.

Implements the PlotRenderer protocol for 3D radiation pattern surface
visualization. Produces self-contained HTML with embedded Plotly.js
(no external CDN dependencies).

Requirements: 4.1, 4.2, 4.3, 4.4, 4.10, 5.5, 8.10
"""

from __future__ import annotations

import html as html_module
from typing import Optional

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio

from .protocol import PlotResult2D, PlotResult3D
from .watermark import WatermarkConfig


class _PlotlyRenderer:
    """Concrete renderer using Plotly for 3D surface plots.

    Implements the PlotRenderer protocol. Stateless — each method call
    produces output from input data alone.

    NOTE: This class is internal. Use the renderer factory
    (``renderers.get_renderer``) to obtain instances in production code.
    Direct instantiation is permitted in test code for isolation testing.
    """

    def render_swr_plot(
        self,
        frequencies_mhz: list[float],
        swr_values: list[float],
        min_swr_freq: float,
        bandwidth_edges: Optional[tuple[float, float]],
        format: str,
        watermark: Optional[WatermarkConfig] = None,
        width_px: Optional[int] = None,
        height_px: Optional[int] = None,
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
        width_px: Optional[int] = None,
        height_px: Optional[int] = None,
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
        width_px: Optional[int] = None,
        height_px: Optional[int] = None,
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
        width_px: Optional[int] = None,
        height_px: Optional[int] = None,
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
        width_px: Optional[int] = None,
        height_px: Optional[int] = None,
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
        # Note: Plotly 6.x changed include_plotlyjs=True to link to CDN.
        # Use "inline" to force the full Plotly.js bundle to be embedded
        # directly in the HTML (no external dependencies).
        html_content = pio.to_html(
            fig,
            include_plotlyjs="inline",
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

    def render_geometry(
        self,
        wires: list[dict],
        feed_points: list[tuple[float, float, float]],
        ground_type: Optional[str],
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult3D:
        """Render a 3D visualization of the antenna wire geometry.

        Shows wire elements as 3D line segments, feed point markers as colored
        dots, and an optional semi-transparent ground plane at z=0.

        Args:
            wires: List of wire dicts with x1, y1, z1, x2, y2, z2 keys.
            feed_points: List of (x, y, z) tuples for feed point positions.
            ground_type: Ground type string or None. Ground plane shown for
                "perfect" or "real".
            watermark: Optional watermark configuration.

        Returns:
            PlotResult3D with self-contained HTML content.
        """
        traces = []

        # --- Render wires as line segments ---
        for i, wire in enumerate(wires):
            traces.append(
                go.Scatter3d(
                    x=[wire["x1"], wire["x2"]],
                    y=[wire["y1"], wire["y2"]],
                    z=[wire["z1"], wire["z2"]],
                    mode="lines",
                    line=dict(color="#1f77b4", width=5),
                    name=f"Wire {i}",
                    showlegend=(i == 0),
                    legendgroup="wires",
                    hoverinfo="text",
                    text=[
                        f"Wire {i} start ({wire['x1']:.3f}, {wire['y1']:.3f}, {wire['z1']:.3f})",
                        f"Wire {i} end ({wire['x2']:.3f}, {wire['y2']:.3f}, {wire['z2']:.3f})",
                    ],
                )
            )

        # --- Render feed points as markers ---
        if feed_points:
            fp_x = [p[0] for p in feed_points]
            fp_y = [p[1] for p in feed_points]
            fp_z = [p[2] for p in feed_points]
            traces.append(
                go.Scatter3d(
                    x=fp_x,
                    y=fp_y,
                    z=fp_z,
                    mode="markers",
                    marker=dict(color="red", size=8, symbol="circle"),
                    name="Feed point",
                    showlegend=True,
                    hoverinfo="text",
                    text=[
                        f"Feed ({x:.3f}, {y:.3f}, {z:.3f})"
                        for x, y, z in feed_points
                    ],
                )
            )

        # --- Render ground plane if applicable ---
        if ground_type in ("perfect", "real"):
            # Compute ground plane extent from wire bounding box + 20% padding
            all_x = [w["x1"] for w in wires] + [w["x2"] for w in wires]
            all_y = [w["y1"] for w in wires] + [w["y2"] for w in wires]
            x_min, x_max = min(all_x), max(all_x)
            y_min, y_max = min(all_y), max(all_y)

            # Add 20% padding (minimum 0.5m extent to avoid degenerate planes)
            x_range = max(x_max - x_min, 0.5)
            y_range = max(y_max - y_min, 0.5)
            pad_x = x_range * 0.2
            pad_y = y_range * 0.2
            gx_min = x_min - pad_x
            gx_max = x_max + pad_x
            gy_min = y_min - pad_y
            gy_max = y_max + pad_y

            # Simple 2x2 mesh at z=0 (just 4 corners)
            gx = [gx_min, gx_max]
            gy = [gy_min, gy_max]
            gz = [[0.0, 0.0], [0.0, 0.0]]

            traces.append(
                go.Surface(
                    x=gx,
                    y=gy,
                    z=gz,
                    colorscale=[[0, "rgb(139,115,85)"], [1, "rgb(139,115,85)"]],
                    opacity=0.3,
                    showscale=False,
                    name="Ground",
                    hoverinfo="skip",
                )
            )

        # --- Build figure ---
        fig = go.Figure(data=traces)

        # Compute camera position to frame the entire model on first load.
        # With aspectmode="data", Plotly preserves the true geometric
        # proportions. The camera eye coordinates are in a normalized
        # coordinate system where the data center is (0,0,0) and the scene
        # is scaled so the longest data axis spans roughly 1 unit. The
        # default eye (1.25, 1.25, 1.25) assumes roughly cubic data.
        #
        # For elongated antennas (dipoles, yagis) the scene is very stretched
        # along one axis, so we need the camera further out along ALL axes
        # to keep the full model in view without manual zoom-out.
        all_x = [w["x1"] for w in wires] + [w["x2"] for w in wires]
        all_y = [w["y1"] for w in wires] + [w["y2"] for w in wires]
        all_z = [w["z1"] for w in wires] + [w["z2"] for w in wires]
        dx = max(all_x) - min(all_x) if all_x else 1.0
        dy = max(all_y) - min(all_y) if all_y else 1.0
        dz = max(all_z) - min(all_z) if all_z else 1.0
        max_extent = max(dx, dy, dz, 1e-9)
        diag = (dx**2 + dy**2 + dz**2) ** 0.5

        # The aspect ratio tells us how elongated the bounding box is.
        # 1.0 = cube, sqrt(2) ≈ 1.41 for a square plate, sqrt(3) ≈ 1.73
        # for a pure line in 3D diagonal.
        aspect_ratio = diag / max_extent if max_extent > 0 else 1.0

        # Compute per-axis camera distance. Each axis needs the eye far
        # enough away that the full extent along that axis is visible.
        # We normalize each extent by max_extent (which maps to ~1 in
        # Plotly's scene), then ensure a minimum standoff.
        norm_x = dx / max_extent if max_extent > 0 else 1.0
        norm_y = dy / max_extent if max_extent > 0 else 1.0
        norm_z = dz / max_extent if max_extent > 0 else 1.0

        # Base distance of 1.8 per normalized unit, plus a flat standoff
        # of 1.0 to ensure thin dimensions don't collapse the view.
        # This ensures even a pure line antenna is fully visible.
        eye_x = 1.8 * max(norm_x, 0.3) + 1.0
        eye_y = 1.8 * max(norm_y, 0.3) + 1.0
        eye_z = (1.8 * max(norm_z, 0.3) + 1.0) * 0.7  # Lower elevation

        fig.update_layout(
            title="Antenna Geometry",
            scene=dict(
                xaxis=dict(title="X (m)"),
                yaxis=dict(title="Y (m)"),
                zaxis=dict(title="Z (m)"),
                aspectmode="data",
                camera=dict(
                    eye=dict(x=eye_x, y=eye_y, z=eye_z),
                ),
            ),
            margin=dict(l=0, r=0, t=40, b=0),
            showlegend=True,
            legend=dict(
                x=1,
                y=1,
                xanchor="right",
                yanchor="top",
                bgcolor="rgba(255,255,255,0.8)",
                bordercolor="rgba(0,0,0,0.3)",
                borderwidth=1,
                font=dict(size=11),
            ),
        )

        # Generate self-contained HTML with embedded Plotly.js
        html_content = pio.to_html(
            fig,
            include_plotlyjs="inline",
            full_html=True,
        )

        # Apply watermark if configured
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
            escaped_text = html_module.escape(watermark.text)
            watermark_inner = (
                f'<span style="'
                f"font-family: Arial, sans-serif; "
                f"font-size: 14px; "
                f"color: gray; "
                f"pointer-events: none; "
                f'">{escaped_text}</span>'
            )
        else:
            # Image watermark (base64-encoded)
            watermark_inner = (
                f'<img src="data:image/png;base64,{watermark.image_base64}" '
                f'style="max-width: 15vmin; max-height: 15vmin; '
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


# Public alias for backward compatibility and test code.
# Production code should use the renderers.get_renderer() factory.
PlotlyRenderer = _PlotlyRenderer
