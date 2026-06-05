# Feature: analysis-visualization, Property 20: Watermark Text XOR Image
"""Property-based test: WatermarkConfig rejects both text+image set simultaneously,
and rejects neither set.

**Validates: Requirements 8.2**
"""

import base64

import hypothesis.strategies as st
from hypothesis import given, settings
from pydantic import ValidationError
import pytest

from nec2_mcp_server.renderers.watermark import WatermarkConfig


# =============================================================================
# Hypothesis Strategies
# =============================================================================

text_values = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N")),
    min_size=1,
    max_size=50,
)

# Minimal valid 1x1 PNG (67 bytes) — used as a realistic image_base64 value.
_MINIMAL_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"  # PNG signature
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx"
    b"\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
_MINIMAL_PNG_B64 = base64.b64encode(_MINIMAL_PNG_BYTES).decode()

# Strategy that always produces valid PNG base64
png_base64_values = st.just(_MINIMAL_PNG_B64)


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(text=text_values, image=png_base64_values)
def test_both_text_and_image_raises(text, image):
    """Property: WatermarkConfig rejects both text+image set simultaneously.

    **Validates: Requirements 8.2**
    """
    with pytest.raises(ValidationError):
        WatermarkConfig(text=text, image_base64=image)


@settings(max_examples=50)
@given(data=st.just(None))
def test_neither_text_nor_image_raises(data):
    """Property: WatermarkConfig rejects neither set.

    **Validates: Requirements 8.2**
    """
    with pytest.raises(ValidationError):
        WatermarkConfig(text=None, image_base64=None)


@settings(max_examples=50)
@given(text=text_values)
def test_text_only_succeeds(text):
    """Property: WatermarkConfig(text=X) succeeds.

    **Validates: Requirements 8.2**
    """
    config = WatermarkConfig(text=text)
    assert config.text == text
    assert config.image_base64 is None


@settings(max_examples=50)
@given(image=png_base64_values)
def test_image_only_succeeds(image):
    """Property: WatermarkConfig(image_base64=Y) succeeds.

    **Validates: Requirements 8.2**
    """
    config = WatermarkConfig(image_base64=image)
    assert config.image_base64 == image
    assert config.text is None
