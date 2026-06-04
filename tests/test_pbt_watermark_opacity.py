# Feature: analysis-visualization, Property 21: Watermark Opacity Validation
"""Property-based test: WatermarkConfig rejects opacity < 0.05 or > 0.5.
Accepts [0.05, 0.5].

**Validates: Requirements 8.3**
"""

import hypothesis.strategies as st
from hypothesis import given, settings
from pydantic import ValidationError
import pytest

from nec2_mcp_server.renderers.watermark import WatermarkConfig


# =============================================================================
# Property Tests
# =============================================================================


@settings(max_examples=50)
@given(opacity=st.floats(min_value=0.05, max_value=0.5))
def test_valid_opacity_succeeds(opacity):
    """Property: Any opacity in [0.05, 0.5] succeeds.

    **Validates: Requirements 8.3**
    """
    config = WatermarkConfig(text="test", opacity=opacity)
    assert config.opacity == opacity


@settings(max_examples=50)
@given(opacity=st.floats(min_value=-10.0, max_value=0.04999))
def test_opacity_below_range_rejected(opacity):
    """Property: Any opacity < 0.05 raises ValidationError.

    **Validates: Requirements 8.3**
    """
    with pytest.raises(ValidationError):
        WatermarkConfig(text="test", opacity=opacity)


@settings(max_examples=50)
@given(opacity=st.floats(min_value=0.50001, max_value=10.0))
def test_opacity_above_range_rejected(opacity):
    """Property: Any opacity > 0.5 raises ValidationError.

    **Validates: Requirements 8.3**
    """
    with pytest.raises(ValidationError):
        WatermarkConfig(text="test", opacity=opacity)
