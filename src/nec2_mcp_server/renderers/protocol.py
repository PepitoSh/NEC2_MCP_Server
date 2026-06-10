"""PlotRenderer Protocol and result data classes.

Defines the abstract interface for all plot generation in the NEC2 MCP server.
The tool layer depends ONLY on this protocol — never import matplotlib or plotly
in tools.py or model_manager.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional, Protocol, runtime_checkable

if TYPE_CHECKING:
    from .watermark import WatermarkConfig


@dataclass
class PlotResult2D:
    """Result of a 2D rendering operation.

    Attributes:
        image_bytes: SVG or PNG content as raw bytes.
        mime_type: MIME type string — "image/svg+xml" or "image/png".
        width_px: Image width in pixels (200–4096).
        height_px: Image height in pixels (200–4096).
    """

    image_bytes: bytes
    mime_type: str
    width_px: int
    height_px: int


@dataclass
class PlotResult3D:
    """Result of a 3D rendering operation.

    Attributes:
        html_content: Self-contained HTML with embedded Plotly.js.
        content_type: Always "text/html".
    """

    html_content: str
    content_type: str


@runtime_checkable
class PlotRenderer(Protocol):
    """Abstract interface for all plot generation.

    The tool layer depends ONLY on this protocol.
    Never import matplotlib or plotly in tools.py or model_manager.py.

    Each method accepts an optional WatermarkConfig parameter to overlay
    branding or provenance information on the generated plot.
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

        Args:
            frequencies_mhz: Frequency values for the X-axis.
            swr_values: Corresponding SWR values for the Y-axis.
            min_swr_freq: Frequency at which SWR is minimum (for marker).
            bandwidth_edges: Optional tuple of (low, high) frequencies for
                2:1 SWR bandwidth markers. None if bandwidth not available.
            format: Output format — "svg" or "png".
            watermark: Optional watermark configuration.
            width_px: Image width in pixels (100–2000). None uses default.
            height_px: Image height in pixels (100–2000). None uses default.

        Returns:
            PlotResult2D with the rendered image.
        """
        ...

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

        Args:
            frequencies_mhz: Frequency values (for ordering the locus).
            resistances: Resistance values in ohms.
            reactances: Reactance values in ohms.
            reference_impedance: Reference impedance for normalization.
            format: Output format — "svg" or "png".
            watermark: Optional watermark configuration.
            width_px: Image width in pixels (100–2000). None uses default.
            height_px: Image height in pixels (100–2000). None uses default.

        Returns:
            PlotResult2D with the rendered image.
        """
        ...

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

        Args:
            frequencies_mhz: Frequency values for the X-axis.
            resistances: Resistance values in ohms.
            reactances: Reactance values in ohms.
            format: Output format — "svg" or "png".
            watermark: Optional watermark configuration.
            width_px: Image width in pixels (100–2000). None uses default.
            height_px: Image height in pixels (100–2000). None uses default.

        Returns:
            PlotResult2D with the rendered image.
        """
        ...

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

        Args:
            angles_deg: Angle values in degrees for the primary trace.
            gains_dbi: Gain values in dBi for the primary trace.
            plane_label: Label for the primary trace (e.g., "E-plane").
            second_trace: Optional second trace as (angles, gains, label).
                Used when plane="both" to overlay both planes.
            format: Output format — "svg" or "png".
            watermark: Optional watermark configuration.
            width_px: Image width in pixels (100–2000). None uses default.
            height_px: Image height in pixels (100–2000). None uses default.

        Returns:
            PlotResult2D with the rendered image.
        """
        ...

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

        Args:
            angles_deg: Angle values in degrees for the X-axis (primary trace).
            gains_dbi: Gain values in dBi for the Y-axis (primary trace).
            plane_label: Label for the primary trace (e.g., "E-plane").
            second_trace: Optional second trace as (angles, gains, label).
                Used when plane="both" to overlay both planes.
            format: Output format — "svg" or "png".
            watermark: Optional watermark configuration.
            width_px: Image width in pixels (100–2000). None uses default.
            height_px: Image height in pixels (100–2000). None uses default.

        Returns:
            PlotResult2D with the rendered image.
        """
        ...

    def render_3d_surface(
        self,
        theta_deg: list[float],
        phi_deg: list[float],
        gain_dbi_grid: list[list[float]],
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult3D:
        """Render a 3D radiation pattern surface plot.

        The surface radius in each direction is proportional to linear power
        gain: 10^(gain_dbi/10), normalized so peak radius = 1.0 with a
        minimum display radius of 0.01 for deep nulls.

        Args:
            theta_deg: Sorted unique theta (elevation) angles in degrees.
            phi_deg: Sorted unique phi (azimuth) angles in degrees.
            gain_dbi_grid: 2D grid of gain values [theta_idx][phi_idx] in dBi.
            watermark: Optional watermark configuration.

        Returns:
            PlotResult3D with self-contained HTML content.
        """
        ...

    def render_geometry(
        self,
        wires: list[dict],
        feed_points: list[tuple[float, float, float]],
        ground_type: Optional[str],
        watermark: Optional[WatermarkConfig] = None,
    ) -> PlotResult3D:
        """Render a 3D visualization of the antenna wire geometry.

        Shows wire elements as line segments, feed point markers, and an
        optional ground plane at z=0.

        Args:
            wires: List of wire dicts with x1, y1, z1, x2, y2, z2 keys.
            feed_points: List of (x, y, z) tuples for feed point marker positions.
            ground_type: Ground type string ("free_space", "perfect", "real")
                or None. Ground plane shown for "perfect" or "real".
            watermark: Optional watermark configuration.

        Returns:
            PlotResult3D with self-contained HTML content.
        """
        ...
