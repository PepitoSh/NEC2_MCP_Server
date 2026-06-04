"""Script to write the correct matplotlib_renderer.py content."""
import os

TARGET = os.path.join(
    os.path.dirname(__file__),
    "src", "nec2_mcp_server", "renderers", "matplotlib_renderer.py"
)

CONTENT = '''\
"""Matplotlib-based renderer for 2D plots.

Implements the PlotRenderer protocol for SWR, Smith chart, impedance,
polar radiation pattern, and rectangular radiation pattern plots.
Supports SVG and PNG output formats.
"""

from __future__ import annotations

import io
from typing import Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .protocol import PlotResult2D, PlotResult3D
from .watermark import WatermarkConfig

# Default figure size: 800x600 pixels at 100 dpi = 8x6 inches
_DEFAULT_WIDTH_INCHES = 8.0
_DEFAULT_HEIGHT_INCHES = 6.0
_DEFAULT_DPI = 100


def _apply_watermark(fig: plt.Figure, watermark: Optional[WatermarkConfig]) -> None:
    """Apply a watermark to a matplotlib figure if configured."""
    if watermark is None:
        return

    # Determine position coordinates (normalized figure coordinates)
    position_map = {
        "bottom_right": (0.95, 0.05),
        "bottom_left": (0.05, 0.05),
        "top_right": (0.95, 0.95),
        "top_left": (0.05, 0.95),
        "center": (0.5, 0.5),
    }
    x, y = position_map.get(watermark.position, (0.95, 0.05))

    # Determine horizontal alignment based on position
    if "right" in watermark.position:
        ha = "right"
    elif "left" in watermark.position:
        ha = "left"
    else:
        ha = "center"

    # Determine vertical alignment based on position
    if "top" in watermark.position:
        va = "top"
    elif "bottom" in watermark.position:
        va = "bottom"
    else:
        va = "center"

    if watermark.text is not None:
        fig.text(
            x,
            y,
            watermark.text,
            fontsize=watermark.font_size_px,
            alpha=watermark.opacity,
            ha=ha,
            va=va,
            color="gray",
            transform=fig.transFigure,
        )
    elif watermark.image_base64 is not None:
        # For image watermarks, decode and place as an inset image
        import base64

        image_data = base64.b64decode(watermark.image_base64)
        image_buf = io.BytesIO(image_data)
        try:
            from matplotlib.image import imread

            img = imread(image_buf, format="png")
            # Scale image to max 15% of figure width
            fig_width_px = fig.get_figwidth() * fig.dpi
            fig_height_px = fig.get_figheight() * fig.dpi
            img_height, img_width = img.shape[:2]
            max_width = fig_width_px * 0.15
            scale = min(max_width / img_width, 1.0)
            # Create an axes for the watermark image
            img_w_norm = (img_width * scale) / fig_width_px
            img_h_norm = (img_height * scale) / fig_height_px
            # Adjust position to keep image within bounds
            img_x = x - img_w_norm if "right" in watermark.position else x
            img_y = y - img_h_norm if "top" in watermark.position else y
            ax_img = fig.add_axes(
                [img_x, img_y, img_w_norm, img_h_norm], anchor="SE"
            )
            ax_img.imshow(img, alpha=watermark.opacity)
            ax_img.axis("off")
        except Exception:
            # If image watermark fails, silently skip
            pass


class MatplotlibRenderer:
    """Concrete renderer using matplotlib for all 2D plot types.

    Implements the PlotRenderer protocol. Stateless \u2014 each method call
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
        """Render an SWR vs frequency plot.

        Produces a linear Y-axis (SWR starting at 1.0) and linear X-axis
        (frequency in MHz). Includes a red dashed line at SWR=2.0, a marker
        at the minimum SWR point, and optional vertical dashed lines at
        bandwidth edges.

        Requirements: 2.5, 2.6, 5.4, 8.1
        """
        fig, ax = plt.subplots(
            figsize=(_DEFAULT_WIDTH_INCHES, _DEFAULT_HEIGHT_INCHES),
            dpi=_DEFAULT_DPI,
        )

        try:
            # Plot SWR trace
            ax.plot(frequencies_mhz, swr_values, "b-", linewidth=1.5, label="SWR")

            # Red dashed horizontal line at SWR = 2.0
            ax.axhline(
                y=2.0, color="red", linestyle="--", linewidth=1.0, label="SWR = 2:1"
            )

            # Marker at minimum SWR point
            min_swr_idx = None
            for i, freq in enumerate(frequencies_mhz):
                if abs(freq - min_swr_freq) < 1e-9:
                    min_swr_idx = i
                    break
            if min_swr_idx is None:
                # Find closest frequency
                min_swr_idx = min(
                    range(len(frequencies_mhz)),
                    key=lambda i: abs(frequencies_mhz[i] - min_swr_freq),
                )
            min_swr_value = swr_values[min_swr_idx]
            ax.plot(
                min_swr_freq,
                min_swr_value,
                "rv",
                markersize=10,
                label=f"Min SWR = {min_swr_value:.2f} @ {min_swr_freq:.3f} MHz",
            )

            # Bandwidth edges as vertical dashed lines
            if bandwidth_edges is not None:
                low_freq, high_freq = bandwidth_edges
                ax.axvline(
                    x=low_freq,
                    color="green",
                    linestyle="--",
                    linewidth=1.0,
                    label=f"2:1 BW edge ({low_freq:.3f} MHz)",
                )
                ax.axvline(
                    x=high_freq,
                    color="green",
                    linestyle="--",
                    linewidth=1.0,
                    label=f"2:1 BW edge ({high_freq:.3f} MHz)",
                )

            # Configure axes
            ax.set_xlabel("Frequency (MHz)")
            ax.set_ylabel("SWR")
            ax.set_title("SWR vs Frequency")
            ax.set_ylim(bottom=1.0)
            ax.set_xlim(left=min(frequencies_mhz), right=max(frequencies_mhz))
            ax.grid(True, alpha=0.3)
            ax.legend(loc="best", fontsize=8)

            fig.tight_layout()

            # Apply watermark
            _apply_watermark(fig, watermark)

            # Save to buffer
            buf = io.BytesIO()
            if format == "svg":
                fig.savefig(buf, format="svg", bbox_inches="tight")
                mime_type = "image/svg+xml"
            else:
                fig.savefig(buf, format="png", dpi=_DEFAULT_DPI, bbox_inches="tight")
                mime_type = "image/png"
            buf.seek(0)
            image_bytes = buf.getvalue()

            width_px = int(fig.get_figwidth() * _DEFAULT_DPI)
            height_px = int(fig.get_figheight() * _DEFAULT_DPI)

            return PlotResult2D(
                image_bytes=image_bytes,
                mime_type=mime_type,
                width_px=width_px,
                height_px=height_px,
            )
        finally:
            plt.close(fig)

    def render_smith_chart(
        self,
        frequencies_mhz: list[float],
        resistances: list[float],
        reactances: list[float],
        reference_impedance: float,
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Render a Smith chart with impedance locus."""
        raise NotImplementedError(
            "MatplotlibRenderer.render_smith_chart not yet implemented"
        )

    def render_impedance_plot(
        self,
        frequencies_mhz: list[float],
        resistances: list[float],
        reactances: list[float],
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Render an impedance (R and X) vs frequency plot.

        Plots resistance and reactance as separate traces on a linear Y-axis
        (ohms) vs linear X-axis (frequency in MHz). Uses distinct line styles
        and colors that remain distinguishable in grayscale printing:
        - R (Resistance): solid blue line (darker in grayscale)
        - X (Reactance): dashed orange line (lighter in grayscale)

        Requirements: 2.8, 5.4, 8.1
        """
        fig, ax = plt.subplots(
            figsize=(_DEFAULT_WIDTH_INCHES, _DEFAULT_HEIGHT_INCHES),
            dpi=_DEFAULT_DPI,
        )

        try:
            # Plot R (resistance) as solid blue line - darker in grayscale
            ax.plot(
                frequencies_mhz,
                resistances,
                color="#1f77b4",
                linestyle="-",
                linewidth=1.5,
                label="R (Resistance)",
            )

            # Plot X (reactance) as dashed orange line - lighter in grayscale
            ax.plot(
                frequencies_mhz,
                reactances,
                color="#ff7f0e",
                linestyle="--",
                linewidth=1.5,
                label="X (Reactance)",
            )

            # Configure axes
            ax.set_xlabel("Frequency (MHz)")
            ax.set_ylabel("Impedance (\\u03a9)")
            ax.set_title("Impedance vs Frequency")
            ax.set_xlim(left=min(frequencies_mhz), right=max(frequencies_mhz))
            ax.grid(True, alpha=0.3)
            ax.legend(loc="best")

            fig.tight_layout()

            # Apply watermark
            _apply_watermark(fig, watermark)

            # Save to buffer
            buf = io.BytesIO()
            if format == "svg":
                fig.savefig(buf, format="svg", bbox_inches="tight")
                mime_type = "image/svg+xml"
            else:
                fig.savefig(buf, format="png", dpi=_DEFAULT_DPI, bbox_inches="tight")
                mime_type = "image/png"
            buf.seek(0)
            image_bytes = buf.getvalue()

            width_px = int(fig.get_figwidth() * _DEFAULT_DPI)
            height_px = int(fig.get_figheight() * _DEFAULT_DPI)

            return PlotResult2D(
                image_bytes=image_bytes,
                mime_type=mime_type,
                width_px=width_px,
                height_px=height_px,
            )
        finally:
            plt.close(fig)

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
        """Not supported by MatplotlibRenderer \u2014 use PlotlyRenderer for 3D."""
        raise NotImplementedError(
            "MatplotlibRenderer does not support 3D surface rendering"
        )
'''

with open(TARGET, 'w', encoding='utf-8') as f:
    f.write(CONTENT)

print(f"Written {len(CONTENT)} chars to {TARGET}")
