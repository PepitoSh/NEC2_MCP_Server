"""Patch script to implement render_rectangular_pattern in matplotlib_renderer.py."""
import os

filepath = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "src", "nec2_mcp_server", "renderers", "matplotlib_renderer.py"
)

with open(filepath, "r") as f:
    content = f.read()

old_method = '''    def render_rectangular_pattern(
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
        )'''

new_method = '''    def render_rectangular_pattern(
        self,
        angles_deg: list[float],
        gains_dbi: list[float],
        plane_label: str,
        second_trace: Optional[tuple[list[float], list[float], str]],
        format: str,
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult2D:
        """Render a rectangular (Cartesian) radiation pattern plot.

        Produces a standard Cartesian plot with angle on X-axis (0-360 degrees)
        and gain (dBi) on Y-axis. Linear-in-dB Y-axis scale. Supports single
        or dual trace with legend.

        Requirements: 3.6, 3.7, 5.4, 8.1

        Args:
            angles_deg: Angle values in degrees for the primary trace.
            gains_dbi: Gain values in dBi for the primary trace.
            plane_label: Label for the primary trace (e.g., "E-plane").
            second_trace: Optional second trace as (angles, gains, label).
            format: Output format -- "svg" or "png".
            watermark: Optional watermark configuration.

        Returns:
            PlotResult2D with the rendered image.
        """
        fig, ax = plt.subplots(
            figsize=(_DEFAULT_WIDTH_INCHES, _DEFAULT_HEIGHT_INCHES),
            dpi=_DEFAULT_DPI,
        )

        try:
            # Plot primary trace
            ax.plot(
                angles_deg, gains_dbi, color="blue", linewidth=1.5, label=plane_label
            )

            # Plot second trace if provided
            if second_trace is not None:
                second_angles, second_gains, second_label = second_trace
                ax.plot(
                    second_angles,
                    second_gains,
                    color="red",
                    linewidth=1.5,
                    linestyle="--",
                    label=second_label,
                )

            # Show legend when there are multiple traces
            if second_trace is not None:
                ax.legend(loc="best")

            # Configure axes
            ax.set_xlabel("Angle (degrees)")
            ax.set_ylabel("Gain (dBi)")
            ax.set_xlim(0, 360)
            ax.grid(True, alpha=0.3)
            ax.set_title("Radiation Pattern")

            fig.tight_layout()

            # Apply watermark if configured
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
            plt.close(fig)'''

if old_method in content:
    content = content.replace(old_method, new_method)
    with open(filepath, "w") as f:
        f.write(content)
    print(f"Successfully patched render_rectangular_pattern ({len(content)} chars)")
else:
    print("ERROR: Could not find the old method stub to replace!")
    # Try to show what's near render_rectangular_pattern
    idx = content.find("render_rectangular_pattern")
    if idx >= 0:
        print(f"Found at index {idx}")
        print(repr(content[idx:idx+200]))
    else:
        print("Method name not found at all!")
