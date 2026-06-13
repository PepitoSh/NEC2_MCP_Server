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
        "bottom_right": (0.98, 0.02),
        "bottom_left": (0.02, 0.02),
        "top_right": (0.98, 0.98),
        "top_left": (0.02, 0.98),
        "center": (0.5, 0.5),
    }
    x, y = position_map.get(watermark.position, (0.98, 0.02))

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
        # For image watermarks, decode and place as an inset image.
        # WatermarkConfig validates PNG format at construction time, so
        # base64 decoding and PNG reading should always succeed here.
        import base64

        image_data = base64.b64decode(watermark.image_base64)
        image_buf = io.BytesIO(image_data)
        from matplotlib.image import imread

        try:
            img = imread(image_buf, format="png")
        except Exception as e:
            raise ValueError(
                f"Failed to render watermark image: {e}"
            )
        # Scale image to max 15% of figure's smallest dimension
        fig_width_px = fig.get_figwidth() * fig.dpi
        fig_height_px = fig.get_figheight() * fig.dpi
        min_dimension = min(fig_width_px, fig_height_px)
        img_height, img_width = img.shape[:2]
        max_size = min_dimension * 0.15
        scale = min(max_size / max(img_width, img_height), 1.0)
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


class _MatplotlibRenderer:
    """Concrete renderer using matplotlib for all 2D plot types.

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
        """Render an SWR vs frequency plot.

        Produces a logarithmic Y-axis (SWR starting at 1.0) and linear X-axis
        (frequency in MHz). Includes a red dashed line at SWR=2.0.

        If the minimum SWR falls within the sweep (not at the first or last
        frequency point), a marker is drawn and an explicit frequency label
        is added to the X-axis. If the minimum SWR is at an edge, an
        annotation indicates the optimal SWR is outside the simulated range.

        Optional vertical dashed lines mark 2:1 bandwidth edges.
        Legend is always placed at the top of the chart.

        Requirements: 2.5, 2.6, 5.4, 8.1
        """
        import matplotlib.ticker as ticker

        fig_w = (width_px / _DEFAULT_DPI) if width_px else _DEFAULT_WIDTH_INCHES
        fig_h = (height_px / _DEFAULT_DPI) if height_px else _DEFAULT_HEIGHT_INCHES

        fig, ax = plt.subplots(
            figsize=(fig_w, fig_h),
            dpi=_DEFAULT_DPI,
        )

        try:
            # Plot SWR trace — clip_on=False so the line reaches plot edges
            ax.plot(frequencies_mhz, swr_values, "b-", linewidth=1.5, label="SWR",
                    clip_on=False)

            # Red dashed horizontal line at SWR = 2.0
            ax.axhline(
                y=2.0, color="red", linestyle="--", linewidth=1.0, label="SWR = 2:1"
            )

            # Locate the minimum SWR index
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

            # Determine if the minimum SWR is at the edge of the frequency range
            is_at_edge = (min_swr_idx == 0) or (min_swr_idx == len(frequencies_mhz) - 1)

            if is_at_edge:
                # Optimal SWR is outside the simulated range — annotate instead
                ax.annotate(
                    "Optimal SWR outside\nsimulated range",
                    xy=(0.5, 0.85),
                    xycoords="axes fraction",
                    fontsize=9,
                    ha="center",
                    color="darkred",
                    fontstyle="italic",
                    bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow", alpha=0.8),
                )
            else:
                # Mark the minimum SWR point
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

            # Configure axes — logarithmic vertical scale
            ax.set_xlabel("Frequency (MHz)")
            ax.set_ylabel("SWR")
            ax.set_title("SWR vs Frequency")
            ax.set_yscale("log")
            ax.set_ylim(bottom=1.0)
            # Set X limits exactly to data boundaries so the curve touches edges
            freq_range = max(frequencies_mhz) - min(frequencies_mhz)
            ax.set_xlim(left=min(frequencies_mhz), right=max(frequencies_mhz))
            ax.grid(True, alpha=0.3, which="both")

            # Format y-axis ticks: explicit ticks at sensible SWR values
            max_swr = max(swr_values)
            # Build candidate ticks from common SWR milestones
            candidate_ticks = [1.0, 1.2, 1.5, 2.0, 3.0, 4.0, 5.0, 7.0, 10.0,
                               15.0, 20.0, 30.0, 50.0, 100.0]
            y_ticks = [t for t in candidate_ticks if t <= max_swr * 1.2]
            if len(y_ticks) < 3:
                y_ticks = candidate_ticks[:4]
            ax.yaxis.set_major_locator(ticker.FixedLocator(y_ticks))
            ax.yaxis.set_major_formatter(ticker.FormatStrFormatter("%g"))
            ax.yaxis.set_minor_formatter(ticker.NullFormatter())

            # Add explicit frequency label on X-axis at min SWR (if not at edge)
            if not is_at_edge:
                # Get current auto-generated ticks
                fig.canvas.draw()  # Force tick generation
                current_ticks = list(ax.get_xticks())

                # Remove any existing tick that's too close to the min SWR freq
                # "Too close" = within 8% of the total axis range to avoid overlap
                proximity_threshold = freq_range * 0.08
                filtered_ticks = [
                    t for t in current_ticks
                    if abs(t - min_swr_freq) > proximity_threshold
                ]

                # Only keep ticks within the axis range
                x_lo = min(frequencies_mhz)
                x_hi = max(frequencies_mhz)
                filtered_ticks = [t for t in filtered_ticks if x_lo <= t <= x_hi]

                # Add the min SWR frequency tick
                filtered_ticks.append(min_swr_freq)
                filtered_ticks.sort()

                ax.set_xticks(filtered_ticks)
                # Format labels: use 3 decimal places for the min SWR freq,
                # auto format for the rest
                labels = []
                for t in filtered_ticks:
                    if abs(t - min_swr_freq) < 1e-9:
                        labels.append(f"{t:.3f}")
                    else:
                        # Use clean formatting (no trailing zeros)
                        labels.append(f"{t:g}")
                ax.set_xticklabels(labels)

            # Legend: vertical stack (one column) placed below the title
            ax.legend(
                loc="upper right",
                fontsize=8,
                ncol=1,
                framealpha=0.9,
                borderaxespad=0.8,
            )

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
        width_px: Optional[int] = None,
        height_px: Optional[int] = None,
    ) -> PlotResult2D:
        """Render a Smith chart with impedance locus.

        Normalizes impedance to reference, draws constant-R and constant-X
        circles/arcs, and plots the impedance locus as connected points in
        the reflection coefficient (Γ) plane.

        The reflection coefficient is computed as:
            Γ = (Z/Z0 - 1) / (Z/Z0 + 1)

        Requirements: 2.7, 5.4, 8.1
        """
        import numpy as np

        # Smith chart uses a square figure. If custom dimensions given, use
        # the smaller dimension to keep it square. Otherwise default 800x800.
        if width_px or height_px:
            size_px = min(width_px or 800, height_px or 800)
            _smith_size_inches = size_px / _DEFAULT_DPI
        else:
            _smith_size_inches = 8.0

        fig, ax = plt.subplots(
            figsize=(_smith_size_inches, _smith_size_inches),
            dpi=_DEFAULT_DPI,
        )

        try:
            ax.set_aspect("equal")
            ax.set_xlim(-1.2, 1.2)
            ax.set_ylim(-1.2, 1.2)
            ax.axis("off")

            # Draw the unit circle (|Γ| = 1 boundary)
            theta = np.linspace(0, 2 * np.pi, 361)
            ax.plot(np.cos(theta), np.sin(theta), "k-", linewidth=1.0)

            # Draw constant-R circles
            # For normalized resistance r, the constant-R circle has:
            #   center = (r / (r + 1), 0)
            #   radius = 1 / (r + 1)
            r_values = [0.0, 0.2, 0.5, 1.0, 2.0, 5.0]
            for r in r_values:
                center_x = r / (r + 1.0)
                radius = 1.0 / (r + 1.0)
                circle_theta = np.linspace(0, 2 * np.pi, 361)
                cx = center_x + radius * np.cos(circle_theta)
                cy = radius * np.sin(circle_theta)
                # Clip to unit circle: only show points where |Γ| <= 1
                mask = cx**2 + cy**2 <= 1.001
                # Plot segments where mask is True
                cx_clipped = np.where(mask, cx, np.nan)
                cy_clipped = np.where(mask, cy, np.nan)
                ax.plot(cx_clipped, cy_clipped, color="gray", linewidth=0.5, alpha=0.6)

            # Draw constant-X arcs
            # For normalized reactance x, the constant-X arc has:
            #   center = (1, 1/x)
            #   radius = 1/|x|
            x_values = [0.2, 0.5, 1.0, 2.0, 5.0]
            for x in x_values:
                for sign in [1.0, -1.0]:
                    x_val = sign * x
                    center_x = 1.0
                    center_y = 1.0 / x_val
                    radius = 1.0 / abs(x_val)
                    arc_theta = np.linspace(0, 2 * np.pi, 361)
                    ax_pts = center_x + radius * np.cos(arc_theta)
                    ay_pts = center_y + radius * np.sin(arc_theta)
                    # Clip to unit circle
                    mask = ax_pts**2 + ay_pts**2 <= 1.001
                    ax_pts_clipped = np.where(mask, ax_pts, np.nan)
                    ay_pts_clipped = np.where(mask, ay_pts, np.nan)
                    ax.plot(
                        ax_pts_clipped,
                        ay_pts_clipped,
                        color="gray",
                        linewidth=0.5,
                        alpha=0.6,
                    )

            # Draw the horizontal axis (real axis of Γ-plane)
            ax.plot([-1, 1], [0, 0], "k-", linewidth=0.5, alpha=0.6)

            # Compute reflection coefficients for the impedance data
            gamma_real = []
            gamma_imag = []
            for r, x in zip(resistances, reactances):
                z_norm = complex(r, x) / reference_impedance
                gamma = (z_norm - 1.0) / (z_norm + 1.0)
                gamma_real.append(gamma.real)
                gamma_imag.append(gamma.imag)

            # Plot impedance locus as connected points in frequency order
            ax.plot(
                gamma_real,
                gamma_imag,
                "b-o",
                linewidth=1.5,
                markersize=4,
                label="Impedance Locus",
            )

            # Mark start and end points
            if len(gamma_real) > 0:
                ax.plot(
                    gamma_real[0],
                    gamma_imag[0],
                    "gs",
                    markersize=8,
                    label=f"Start ({frequencies_mhz[0]:.2f} MHz)",
                )
                if len(gamma_real) > 1:
                    ax.plot(
                        gamma_real[-1],
                        gamma_imag[-1],
                        "r^",
                        markersize=8,
                        label=f"End ({frequencies_mhz[-1]:.2f} MHz)",
                    )

            # Add title and legend
            ax.set_title(f"Smith Chart (Z₀ = {reference_impedance:.0f} Ω)")
            ax.legend(loc="lower left", fontsize=8)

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
        """Render an impedance (R and X) vs frequency plot.

        Plots resistance and reactance as separate traces on a linear Y-axis
        (ohms) vs linear X-axis (frequency in MHz). Uses distinct line styles
        and colors that remain distinguishable in grayscale printing:
        - R (Resistance): solid blue line (darker in grayscale)
        - X (Reactance): dashed red line (lighter in grayscale)

        Requirements: 2.8, 5.4, 8.1
        """
        fig_w = (width_px / _DEFAULT_DPI) if width_px else _DEFAULT_WIDTH_INCHES
        fig_h = (height_px / _DEFAULT_DPI) if height_px else _DEFAULT_HEIGHT_INCHES

        fig, ax = plt.subplots(
            figsize=(fig_w, fig_h),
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
                label="R (\u03a9)",
            )

            # Plot X (reactance) as dashed red line - lighter in grayscale
            ax.plot(
                frequencies_mhz,
                reactances,
                color="#d62728",
                linestyle="--",
                linewidth=1.5,
                label="X (\u03a9)",
            )

            # Horizontal reference line at X=0 (thin gray dashed)
            ax.axhline(
                y=0, color="gray", linestyle="--", linewidth=0.8, alpha=0.7
            )

            # Configure axes
            ax.set_xlabel("Frequency (MHz)")
            ax.set_ylabel("Impedance (\u03a9)")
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
        width_px: Optional[int] = None,
        height_px: Optional[int] = None,
    ) -> PlotResult2D:
        """Render a polar radiation pattern plot.

        Produces a polar plot with linear-in-dB radial scale, angular axis
        for cut angle, and max gain direction at the top. The radial axis
        spans from the peak gain down to at least 40 dB below peak.

        Default figure size is 800x800 px (square) for proper polar aspect.

        Requirements: 3.5, 3.7, 5.4, 8.1
        """
        import numpy as np

        # Polar plots use a square figure. If custom dimensions given, use
        # the smaller dimension to keep it square. Otherwise default 800x800.
        if width_px or height_px:
            size_px = min(width_px or 800, height_px or 800)
            _POLAR_SIZE_INCHES = size_px / _DEFAULT_DPI
        else:
            _POLAR_SIZE_INCHES = 8.0

        fig, ax = plt.subplots(
            subplot_kw={"projection": "polar"},
            figsize=(_POLAR_SIZE_INCHES, _POLAR_SIZE_INCHES),
            dpi=_DEFAULT_DPI,
        )

        try:
            # Convert angles to radians for matplotlib polar plot
            angles_rad = np.deg2rad(angles_deg)

            # Determine the peak gain across all traces for consistent scaling
            all_gains = list(gains_dbi)
            if second_trace is not None:
                all_gains.extend(second_trace[1])
            peak_gain = max(all_gains)

            # Enforce at least 40 dB dynamic range below peak
            min_gain = peak_gain - 40.0

            # Clip gains to the radial axis range
            clipped_gains = [max(g, min_gain) for g in gains_dbi]

            # Plot primary trace
            ax.plot(
                angles_rad,
                clipped_gains,
                "b-",
                linewidth=1.5,
                label=plane_label,
            )

            # Plot second trace if provided (dual plane mode)
            if second_trace is not None:
                second_angles_deg, second_gains_dbi, second_label = second_trace
                second_angles_rad = np.deg2rad(second_angles_deg)
                second_clipped = [max(g, min_gain) for g in second_gains_dbi]
                ax.plot(
                    second_angles_rad,
                    second_clipped,
                    color="#ff7f0e",
                    linestyle="--",
                    linewidth=1.5,
                    label=second_label,
                )

            # Configure radial axis: peak at outer edge, min_gain at center
            ax.set_ylim(min_gain, peak_gain)

            # Set theta zero location to top (North) so max gain is at top
            ax.set_theta_zero_location("N")

            # Set theta direction to clockwise (standard for antenna patterns)
            ax.set_theta_direction(-1)

            # Configure radial grid labels (show dBi values)
            # Create evenly spaced radial ticks
            gain_range = peak_gain - min_gain
            num_ticks = 5
            tick_step = gain_range / num_ticks
            r_ticks = [min_gain + i * tick_step for i in range(num_ticks + 1)]
            ax.set_yticks(r_ticks)
            ax.set_yticklabels(
                [f"{v:.0f}" for v in r_ticks],
                fontsize=7,
            )

            # Set title
            ax.set_title(
                "Radiation Pattern (dBi)",
                va="bottom",
                fontsize=11,
                pad=15,
            )

            # Add legend when dual trace is present
            if second_trace is not None:
                ax.legend(loc="lower right", fontsize=8, bbox_to_anchor=(1.15, -0.05))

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
        """Render a rectangular (Cartesian) radiation pattern plot.

        Produces a linear-in-dB Y-axis (gain in dBi) and a linear X-axis
        (angle in degrees, 0 to 360). Includes grid lines for readability.
        Supports an optional second trace overlay with legend.

        Requirements: 3.6, 3.7, 5.4, 8.1
        """
        fig_w = (width_px / _DEFAULT_DPI) if width_px else _DEFAULT_WIDTH_INCHES
        fig_h = (height_px / _DEFAULT_DPI) if height_px else _DEFAULT_HEIGHT_INCHES

        fig, ax = plt.subplots(
            figsize=(fig_w, fig_h),
            dpi=_DEFAULT_DPI,
        )

        try:
            # Plot primary trace
            ax.plot(
                angles_deg,
                gains_dbi,
                color="#1f77b4",
                linestyle="-",
                linewidth=1.5,
                label=plane_label,
            )

            # Plot optional second trace with different color/linestyle
            if second_trace is not None:
                angles2, gains2, label2 = second_trace
                ax.plot(
                    angles2,
                    gains2,
                    color="#ff7f0e",
                    linestyle="--",
                    linewidth=1.5,
                    label=label2,
                )

            # Configure axes
            ax.set_xlabel("Angle (degrees)")
            ax.set_ylabel("Gain (dBi)")
            ax.set_title("Radiation Pattern")
            ax.set_xlim(0, 360)
            ax.grid(True, alpha=0.3)

            # Add legend if there are multiple traces
            if second_trace is not None:
                ax.legend(loc="best", fontsize=8)
            else:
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

    def render_3d_surface(
        self,
        theta_deg: list[float],
        phi_deg: list[float],
        gain_dbi_grid: list[list[float]],
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult3D:
        """Not supported by MatplotlibRenderer — use PlotlyRenderer for 3D."""
        raise NotImplementedError(
            "MatplotlibRenderer does not support 3D surface rendering"
        )

    def render_geometry(
        self,
        wires: list[dict],
        feed_points: list[tuple[float, float, float]],
        ground_type: Optional[str],
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult3D:
        """Not supported by MatplotlibRenderer — use PlotlyRenderer for 3D."""
        raise NotImplementedError(
            "MatplotlibRenderer does not support 3D geometry rendering"
        )


# Public alias for backward compatibility and test code.
# Production code should use the renderers.get_renderer() factory.
MatplotlibRenderer = _MatplotlibRenderer
