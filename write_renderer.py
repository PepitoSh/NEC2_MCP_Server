"""Helper script to write the matplotlib_renderer.py file."""
import os

target = os.path.join("src", "nec2_mcp_server", "renderers", "matplotlib_renderer.py")

content = '''\
"""Matplotlib-based renderer for 2D plots.

Implements the PlotRenderer protocol for SWR, Smith chart, impedance,
polar radiation pattern, and rectangular radiation pattern plots.
Supports SVG and PNG output formats.
"""

from __future__ import annotations

import io
import math
from typing import Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .protocol import PlotResult2D, PlotResult3D
from .watermark import WatermarkConfig

_DEFAULT_WIDTH_PX = 800
_DEFAULT_HEIGHT_PX = 600
_DPI = 100


def _apply_watermark(fig, watermark: Optional[WatermarkConfig]) -> None:
    """Apply a watermark overlay to a matplotlib figure."""
    if watermark is None:
        return
    position_map = {
        "bottom_right": (0.95, 0.05),
        "bottom_left": (0.05, 0.05),
        "top_right": (0.95, 0.95),
        "top_left": (0.05, 0.95),
        "center": (0.5, 0.5),
    }
    x, y = position_map.get(watermark.position, (0.95, 0.05))
    if "right" in watermark.position:
        ha = "right"
    elif "left" in watermark.position:
        ha = "left"
    else:
        ha = "center"
    if "top" in watermark.position:
        va = "top"
    elif "bottom" in watermark.position:
        va = "bottom"
    else:
        va = "center"
    if watermark.text is not None:
        fig.text(
            x, y, watermark.text,
            fontsize=watermark.font_size_px,
            alpha=watermark.opacity,
            ha=ha, va=va, color="gray", zorder=1000,
        )
    elif watermark.image_base64 is not None:
        import base64
        from matplotlib.offsetbox import AnnotationBbox, OffsetImage
        import matplotlib.image as mpimg
        image_data = base64.b64decode(watermark.image_base64)
        image_buf = io.BytesIO(image_data)
        img_array = mpimg.imread(image_buf, format="png")
        imagebox = OffsetImage(img_array, alpha=watermark.opacity, zoom=0.3)
        ab = AnnotationBbox(
            imagebox, (x, y), frameon=False, xycoords="figure fraction"
        )
        fig.add_artist(ab)


def _figure_to_result(fig, format_str: str) -> PlotResult2D:
    """Convert a matplotlib figure to a PlotResult2D."""
    buf = io.BytesIO()
    if format_str == "png":
        fig.savefig(buf, format="png", dpi=_DPI, bbox_inches="tight")
        mime_type = "image/png"
    else:
        fig.savefig(buf, format="svg", bbox_inches="tight")
        mime_type = "image/svg+xml"
    plt.close(fig)
    buf.seek(0)
    image_bytes = buf.read()
    return PlotResult2D(
        image_bytes=image_bytes,
        mime_type=mime_type,
        width_px=_DEFAULT_WIDTH_PX,
        height_px=_DEFAULT_HEIGHT_PX,
    )


class MatplotlibRenderer:
    """Concrete renderer using matplotlib for all 2D plot types.

    Implements the PlotRenderer protocol. Stateless -- each method call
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
        """Render an SWR vs frequency plot."""
        raise NotImplementedError(
            "MatplotlibRenderer.render_swr_plot not yet implemented"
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
        """Render a Smith chart with impedance locus.

        Normalizes impedance to the reference, draws constant-R and constant-X
        circles, and plots the impedance locus in the Gamma (reflection
        coefficient) plane, colored by frequency.

        Requirements: 2.7, 5.4, 8.1
        """
        fig, ax = plt.subplots(
            figsize=(_DEFAULT_WIDTH_PX / _DPI, _DEFAULT_HEIGHT_PX / _DPI),
            dpi=_DPI,
        )
        ax.set_aspect("equal")
        ax.set_xlim(-1.1, 1.1)
        ax.set_ylim(-1.1, 1.1)
        ax.axis("off")
        ax.set_title("Smith Chart", fontsize=12)

        # Draw unit circle (boundary)
        theta = np.linspace(0, 2 * np.pi, 200)
        ax.plot(np.cos(theta), np.sin(theta), "k-", linewidth=1.0)

        # Draw constant-R circles
        r_values = [0, 0.2, 0.5, 1, 2, 5]
        for r in r_values:
            center_x = r / (r + 1.0)
            radius = 1.0 / (r + 1.0)
            circle_theta = np.linspace(0, 2 * np.pi, 200)
            cx = center_x + radius * np.cos(circle_theta)
            cy = radius * np.sin(circle_theta)
            mask = cx**2 + cy**2 <= 1.0001
            segments: list[tuple[list[float], list[float]]] = []
            seg_x: list[float] = []
            seg_y: list[float] = []
            for i in range(len(cx)):
                if mask[i]:
                    seg_x.append(float(cx[i]))
                    seg_y.append(float(cy[i]))
                else:
                    if seg_x:
                        segments.append((seg_x, seg_y))
                        seg_x = []
                        seg_y = []
            if seg_x:
                segments.append((seg_x, seg_y))
            for sx, sy in segments:
                ax.plot(sx, sy, color="gray", linewidth=0.5, alpha=0.6)

        # Draw constant-X arcs
        x_values = [0.2, 0.5, 1, 2, 5]
        for x_val in x_values:
            for sign in [1, -1]:
                xv = sign * x_val
                cx_arc = 1.0
                cy_arc = 1.0 / xv
                r_arc = 1.0 / abs(xv)
                arc_theta = np.linspace(0, 2 * np.pi, 400)
                arc_x = cx_arc + r_arc * np.cos(arc_theta)
                arc_y = cy_arc + r_arc * np.sin(arc_theta)
                mask = arc_x**2 + arc_y**2 <= 1.0001
                segments = []
                seg_x = []
                seg_y = []
                for i in range(len(arc_x)):
                    if mask[i]:
                        seg_x.append(float(arc_x[i]))
                        seg_y.append(float(arc_y[i]))
                    else:
                        if seg_x:
                            segments.append((seg_x, seg_y))
                            seg_x = []
                            seg_y = []
                if seg_x:
                    segments.append((seg_x, seg_y))
                for sx, sy in segments:
                    ax.plot(sx, sy, color="gray", linewidth=0.5, alpha=0.6)

        # Horizontal axis
        ax.plot([-1, 1], [0, 0], "k-", linewidth=0.5)

        # Compute Gamma for each impedance point
        gamma_real: list[float] = []
        gamma_imag: list[float] = []
        for r, x in zip(resistances, reactances):
            z_norm = complex(r, x) / reference_impedance
            if abs(z_norm + 1) < 1e-12:
                gamma = complex(1.0, 0.0)
            else:
                gamma = (z_norm - 1) / (z_norm + 1)
            gamma_real.append(gamma.real)
            gamma_imag.append(gamma.imag)

        # Sort by frequency for locus ordering
        freq_order = sorted(
            range(len(frequencies_mhz)), key=lambda i: frequencies_mhz[i]
        )
        ordered_gr = [gamma_real[i] for i in freq_order]
        ordered_gi = [gamma_imag[i] for i in freq_order]
        ordered_f = [frequencies_mhz[i] for i in freq_order]

        # Plot locus colored by frequency
        if len(ordered_f) >= 2:
            cmap = plt.get_cmap("viridis")
            fmin = min(ordered_f)
            fmax = max(ordered_f)
            frange = fmax - fmin if (fmax - fmin) > 1e-12 else 1.0
            for i in range(len(ordered_gr) - 1):
                nf = (ordered_f[i] - fmin) / frange
                ax.plot(
                    [ordered_gr[i], ordered_gr[i + 1]],
                    [ordered_gi[i], ordered_gi[i + 1]],
                    color=cmap(nf), linewidth=2.0,
                )
            sm = plt.cm.ScalarMappable(
                cmap=cmap, norm=plt.Normalize(vmin=fmin, vmax=fmax),
            )
            sm.set_array([])
            cbar = fig.colorbar(sm, ax=ax, fraction=0.046, pad=0.04)
            cbar.set_label("Frequency (MHz)")
        else:
            ax.plot(ordered_gr, ordered_gi, "ro", markersize=6)

        # Markers at start/end frequencies
        if ordered_gr:
            ax.plot(
                ordered_gr[0], ordered_gi[0], "go", markersize=6,
                label=f"{ordered_f[0]:.1f} MHz",
            )
            if len(ordered_gr) > 1:
                ax.plot(
                    ordered_gr[-1], ordered_gi[-1], "rs", markersize=6,
                    label=f"{ordered_f[-1]:.1f} MHz",
                )
            ax.legend(loc="lower left", fontsize=8)

        _apply_watermark(fig, watermark)
        return _figure_to_result(fig, format)

    def render_impedance_plot(
        self,
        frequencies_mhz: list[float],
        resistances: list[float],
        reactances: list[float],
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Render an impedance (R and X) vs frequency plot."""
        raise NotImplementedError(
            "MatplotlibRenderer.render_impedance_plot not yet implemented"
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
        """Render a polar radiation pattern plot."""
        raise NotImplementedError(
            "MatplotlibRenderer.render_polar_pattern not yet implemented"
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
        """Render a rectangular (Cartesian) radiation pattern plot."""
        raise NotImplementedError(
            "MatplotlibRenderer.render_rectangular_pattern not yet implemented"
        )

    def render_3d_surface(
        self,
        theta_deg: list[float],
        phi_deg: list[float],
        gain_dbi_grid: list[list[float]],
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult3D:
        """Not supported by MatplotlibRenderer -- use PlotlyRenderer for 3D."""
        raise NotImplementedError(
            "MatplotlibRenderer does not support 3D surface rendering"
        )
'''

with open(target, 'w', encoding='utf-8', newline='\n') as f:
    f.write(content)

print(f"Written {len(content)} bytes to {target}")

# Verify
with open(target) as f:
    lines = f.readlines()
print(f"File has {len(lines)} lines")
count = sum(1 for l in lines if 'render_smith_chart' in l)
print(f"render_smith_chart appears {count} times")
count_ni = sum(1 for l in lines if 'NotImplementedError' in l and 'smith' in l)
print(f"NotImplementedError+smith appears {count_ni} times")
