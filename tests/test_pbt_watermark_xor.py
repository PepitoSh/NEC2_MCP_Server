# Feature: analysis-visualization, Property 20: Watermark Text XOR Image
"""Property-based test: WatermarkConfig rejects both text+image set simultaneously,
and rejects neither set.

**Validates: Requirements 8.2**
"""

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

base64_values = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N")),
    min_size=4,
    max_size=100,
)


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(text=text_values, image=base64_values)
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
@given(image=base64_values)
def test_image_only_succeeds(image):
    """Property: WatermarkConfig(image_base64=Y) succeeds.

    **Validates: Requirements 8.2**
    """
    config = WatermarkConfig(image_base64=image)
    assert config.image_base64 == image
    assert config.text is None
