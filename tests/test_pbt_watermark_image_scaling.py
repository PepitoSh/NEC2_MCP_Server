# Feature: analysis-visualization, Property 22: Watermark Image Scaling
"""Property-based test: Image watermarks with valid PNG images of various
sizes render without crashing. Verify render succeeds with image_base64 set.

**Validates: Requirements 8.6**
"""

import base64
import io
import struct
import zlib

import hypothesis.strategies as st
from hypothesis import given, settings

from nec2_mcp_server.renderers.matplotlib_renderer import MatplotlibRenderer
from nec2_mcp_server.renderers.watermark import WatermarkConfig


# =============================================================================
# Helpers
# =============================================================================


def _make_minimal_png(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    """Create a minimal valid PNG image with a solid color.

    Args:
        width: Image width in pixels (must be >= 1).
        height: Image height in pixels (must be >= 1).
        color: RGB tuple (0-255 each).

    Returns:
        Bytes of a valid PNG file.
    """

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        """Build a PNG chunk with CRC."""
        out = struct.pack(">I", len(data)) + chunk_type + data
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        out += struct.pack(">I", crc)
        return out

    # PNG signature
    sig = b"\x89PNG\r\n\x1a\n"

    # IHDR: width, height, bit depth=8, color type=2 (RGB), compression=0,
    # filter=0, interlace=0
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr = _chunk(b"IHDR", ihdr_data)

    # IDAT: raw image data (filter byte 0 + RGB pixels per row)
    raw_rows = []
    for _ in range(height):
        row = b"\x00"  # filter type: None
        row += bytes(color) * width
        raw_rows.append(row)
    raw_data = b"".join(raw_rows)
    compressed = zlib.compress(raw_data)
    idat = _chunk(b"IDAT", compressed)

    # IEND
    iend = _chunk(b"IEND", b"")

    return sig + ihdr + idat + iend


# =============================================================================
# Hypothesis Strategies
# =============================================================================


@st.composite
def swr_plot_data(draw):
    """Generate valid SWR plot input data."""
    n_points = draw(st.integers(min_value=3, max_value=8))
    freq_start = draw(st.floats(min_value=1.0, max_value=100.0))
    freq_step = draw(st.floats(min_value=0.5, max_value=5.0))

    frequencies = [freq_start + i * freq_step for i in range(n_points)]
    swr_values = [
        draw(st.floats(min_value=1.0, max_value=10.0))
        for _ in range(n_points)
    ]
    min_swr_idx = swr_values.index(min(swr_values))
    min_swr_freq = frequencies[min_swr_idx]

    return frequencies, swr_values, min_swr_freq


@st.composite
def random_png_image(draw):
    """Generate a valid PNG image with random dimensions and color."""
    width = draw(st.integers(min_value=1, max_value=32))
    height = draw(st.integers(min_value=1, max_value=32))
    r = draw(st.integers(min_value=0, max_value=255))
    g = draw(st.integers(min_value=0, max_value=255))
    b = draw(st.integers(min_value=0, max_value=255))
    png_bytes = _make_minimal_png(width, height, (r, g, b))
    return base64.b64encode(png_bytes).decode("ascii")


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=10, deadline=None)
@given(data=swr_plot_data(), image_b64=random_png_image())
def test_image_watermark_no_crash(data, image_b64):
    """Property: Image watermark renders without error with valid PNG images.

    **Validates: Requirements 8.6**
    """
    frequencies, swr_values, min_swr_freq = data

    watermark = WatermarkConfig(image_base64=image_b64)

    renderer = MatplotlibRenderer()

    # Should not raise any exception
    result = renderer.render_swr_plot(
        frequencies_mhz=frequencies,
        swr_values=swr_values,
        min_swr_freq=min_swr_freq,
        bandwidth_edges=None,
        format="svg",
        watermark=watermark,
    )

    # Basic sanity: result should be valid
    assert result.image_bytes is not None
    assert len(result.image_bytes) > 0
    assert result.mime_type == "image/svg+xml"
