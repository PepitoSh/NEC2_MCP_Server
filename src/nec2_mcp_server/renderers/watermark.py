"""Watermark configuration for plot outputs.

Defines the WatermarkConfig dataclass for server-level watermark
configuration. Supports text or image (PNG) watermarks with configurable
opacity and position.

Requirements: 8.1, 8.2, 8.3, 8.4
"""

from __future__ import annotations

import base64
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

# PNG file signature (first 8 bytes)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class WatermarkConfig(BaseModel):
    """Server-level watermark configuration.

    Exactly one of text or image_base64 must be set.
    When image_base64 is provided, it must be valid base64 encoding a PNG image.
    Applied to all generated plot outputs when configured.
    """

    text: Optional[str] = Field(
        default=None,
        description="Watermark text string (e.g., product name or URL).",
    )
    image_base64: Optional[str] = Field(
        default=None,
        description="Base64-encoded PNG image for image watermark.",
    )
    opacity: float = Field(
        default=0.15,
        ge=0.05,
        le=0.5,
        description="Watermark opacity. Must be between 0.05 and 0.5 inclusive.",
    )
    position: Literal[
        "bottom_right", "bottom_left", "top_right", "top_left", "center"
    ] = Field(
        default="bottom_right",
        description="Position of the watermark on the plot.",
    )
    font_size_px: int = Field(
        default=10,
        gt=0,
        description="Font size in pixels for text watermarks (2D plots).",
    )

    @model_validator(mode="after")
    def exactly_one_of_text_or_image(self) -> "WatermarkConfig":
        """Validate that exactly one of text or image_base64 is set."""
        has_text = self.text is not None
        has_image = self.image_base64 is not None
        if has_text and has_image:
            raise ValueError(
                "Exactly one of 'text' or 'image_base64' must be set, not both."
            )
        if not has_text and not has_image:
            raise ValueError(
                "Exactly one of 'text' or 'image_base64' must be set."
            )
        return self

    @model_validator(mode="after")
    def validate_image_is_png(self) -> "WatermarkConfig":
        """Validate that image_base64 is decodable and contains a valid PNG.

        This ensures invalid image configurations are rejected at construction
        time (startup) rather than failing at render time.

        Requirements: 8.7, 8.9
        """
        if self.image_base64 is None:
            return self
        # Validate base64 decoding
        try:
            image_data = base64.b64decode(self.image_base64)
        except Exception as e:
            raise ValueError(
                f"image_base64 is not valid base64: {e}"
            )
        # Validate PNG signature (first 8 bytes)
        if len(image_data) < 8 or image_data[:8] != _PNG_SIGNATURE:
            raise ValueError(
                "image_base64 does not contain a valid PNG image. "
                "Only PNG format is supported for image watermarks."
            )
        return self
