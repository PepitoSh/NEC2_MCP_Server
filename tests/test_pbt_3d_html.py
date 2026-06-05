# Feature: analysis-visualization, Property 8: Self-Contained 3D HTML
"""Property-based test: 3D surface plot HTML is self-contained — no external CDN
references, contains "Plotly", and is valid HTML.

**Validates: Requirements 4.4**

NOTE: These tests render a full Plotly 3D surface with the entire Plotly.js
library embedded inline (~5MB HTML). The module-level constant ensures the
expensive render happens only once per import.

IMPORTANT: Assertions on the ~5MB HTML must not fail with naive substring checks
(e.g., ``'src="https://' not in html``) because the embedded Plotly.js source
code contains such string literals internally. Failing assertions on large strings
trigger pytest's assertion introspection which can deadlock on Windows. Use regex
to check only actual <script src=...> or <link href=...> HTML tags.
"""

import re

import pytest

from nec2_mcp_server.renderers.plotly_renderer import PlotlyRenderer


# =============================================================================
# Fixed test data (deterministic, avoids Plotly rendering overhead per example)
# =============================================================================

_THETA_DEG = [0.0, 60.0, 120.0, 180.0]
_PHI_DEG = [0.0, 90.0, 180.0, 270.0]
_GAIN_GRID = [
    [5.0, 3.0, 2.0, 3.0],
    [7.0, 6.0, 5.0, 6.0],
    [7.0, 6.0, 5.0, 6.0],
    [5.0, 3.0, 2.0, 3.0],
]

# Pre-compute at module level — avoids fixture scoping issues on Windows.
_renderer = PlotlyRenderer()
_result = _renderer.render_3d_surface(
    theta_deg=_THETA_DEG,
    phi_deg=_PHI_DEG,
    gain_dbi_grid=_GAIN_GRID,
)
_RENDERED_HTML = _result.html_content


# =============================================================================
# Property Tests
# =============================================================================


def test_contains_plotly():
    """Property: HTML contains "Plotly" somewhere (embedded library).

    **Validates: Requirements 4.4**
    """
    assert "Plotly" in _RENDERED_HTML, (
        "HTML does not contain 'Plotly' — Plotly.js must be embedded"
    )


def test_valid_html_structure():
    """Property: Output is valid HTML (starts with DOCTYPE/html or contains div).

    **Validates: Requirements 4.4**
    """
    html_lower = _RENDERED_HTML.lower().strip()

    has_doctype = html_lower.startswith("<!doctype")
    has_html_tag = "<html" in html_lower
    has_div = "<div" in html_lower

    assert has_doctype or has_html_tag or has_div, (
        "HTML output is not valid — must start with <!DOCTYPE or <html or contain <div"
    )


def test_no_external_script_src_tags():
    """Property: No <script src='http(s)://...'> tags in the HTML.

    The embedded Plotly.js source code contains internal string constants
    with URLs (e.g., topojsonURL: 'https://cdn.plot.ly/...'). These are NOT
    external resource loads — they're JS string literals never fetched for
    3D surface plots. We only flag actual <script> or <link> tags with
    external src/href attributes.

    **Validates: Requirements 4.4**
    """
    # Check for <script src="https://..."> patterns (actual external loads)
    script_src_pattern = re.compile(
        r'<script[^>]+src\s*=\s*["\']https?://', re.IGNORECASE
    )
    match = script_src_pattern.search(_RENDERED_HTML)
    assert match is None, (
        f"HTML contains external <script src=...> at position {match.start() if match else '?'}"
    )


def test_no_external_link_href_tags():
    """Property: No <link href='http(s)://...'> tags in the HTML.

    **Validates: Requirements 4.4**
    """
    # Check for <link href="https://..."> patterns (external stylesheets/fonts)
    link_href_pattern = re.compile(
        r'<link[^>]+href\s*=\s*["\']https?://', re.IGNORECASE
    )
    match = link_href_pattern.search(_RENDERED_HTML)
    assert match is None, (
        f"HTML contains external <link href=...> at position {match.start() if match else '?'}"
    )
