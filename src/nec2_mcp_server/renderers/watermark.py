"""Watermark configuration for plot outputs.

Defines the WatermarkConfig dataclass for server-level watermark
configuration. Supports text or image watermarks with configurable
opacity and position.

Requirements: 8.1, 8.2, 8.3, 8.4
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


class WatermarkConfig(BaseModel):
    """Server-level watermark configuration.

    Exactly one of text or image_base64 must be set.
    Applied to all generated plot outputs when configured.
    """

    text: Optional[str] = Field(
        default=None,
        description="Watermark text string (e.g., product name or URL).",
    )
    image_base64: Optional[str] = Field(
        default=None,
        description="Base64-encoded PNG or SVG logo for image watermark.",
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
