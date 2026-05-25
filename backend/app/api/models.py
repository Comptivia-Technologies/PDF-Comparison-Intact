from __future__ import annotations

from pydantic import BaseModel, Field


class WordChangeOut(BaseModel):
    old: str | None = Field(None, description="Baseline token (word); null if inserted in revised only.")
    new: str | None = Field(None, description="Revised token; null if removed from baseline only.")


class ChangeOut(BaseModel):
    type: str = Field(
        ...,
        description='One of: "added", "removed", "modified", "style_changed" (same text, font/size/flags/color differ).',
    )
    old: str | None = None
    new: str | None = None
    old_font: str | None = Field(None, description="Baseline PDF font name for this run (subset names are common).")
    new_font: str | None = Field(None, description="New PDF font name for this run.")
    old_size: float | None = Field(None, description="Baseline font size (points).")
    new_size: float | None = Field(None, description="New font size (points).")
    old_flags: int | None = Field(None, description="Baseline PyMuPDF span flags (bold/italic/superscript, etc.).")
    new_flags: int | None = Field(None, description="New span flags.")
    old_color: int | None = Field(None, description="Baseline packed sRGB color int from PyMuPDF.")
    new_color: int | None = Field(None, description="New packed sRGB color int from PyMuPDF.")
    change_label: str = Field(
        ...,
        description='Human-readable category, e.g. "Style changed", "Word changed", "Value changed".',
    )
    line: int | None = Field(
        None,
        description="Approximate text line on the page (from PDF layout); prefers the new PDF line when both exist.",
    )
    word_changes: list[WordChangeOut] = Field(
        default_factory=list,
        description="Word-level edits within this row (whitespace tokens). Empty for pure style-only rows.",
    )


class PageDiffOut(BaseModel):
    page: int
    changes: list[ChangeOut]


class CompareSummaryOut(BaseModel):
    total_pages: int
    pages_with_changes: int


class ImageChangeResult(BaseModel):
    page: int
    image_index: int
    source: str = Field(
        "embedded",
        description='How the image was obtained: "embedded" or "page_render" (full-page raster fallback).',
    )
    is_logo: bool
    logo_confidence: float
    has_changes: bool
    similarity_score: float
    analysis: str
    status: str
    change_categories: list[str] = Field(default_factory=list)
    base_width: int | None = None
    base_height: int | None = None
    new_width: int | None = None
    new_height: int | None = None


class ImageSummaryOut(BaseModel):
    status: str = Field(
        "ok",
        description='Overall image pipeline: "ok", "partial" (some slots failed), or "failed".',
    )
    total_images_base: int = 0
    total_images_new: int = 0
    images_changed: int = 0
    logos_detected: int = 0
    embedded_count_base: int = 0
    embedded_count_new: int = 0
    page_render_count_base: int = 0
    page_render_count_new: int = 0
    warnings: list[str] = Field(default_factory=list)
    error: str | None = Field(None, description="Set when the entire image pipeline failed.")


class CompareResponseOut(BaseModel):
    summary: CompareSummaryOut
    differences: list[PageDiffOut]
    images: list[ImageChangeResult] = Field(default_factory=list)
    image_summary: ImageSummaryOut = Field(default_factory=ImageSummaryOut)
