from __future__ import annotations

import io
from dataclasses import dataclass

import imagehash
from PIL import Image

from app.services.image_extractor import ImageData

MAX_PHASH_DISTANCE = 64
SIMILARITY_UNCHANGED = 0.95
SIZE_CHANGE_RATIO = 0.10


@dataclass(frozen=True)
class ImageCompareResult:
    has_changes: bool
    similarity_score: float
    analysis: str
    status: str
    change_categories: list[str]
    base_width: int | None
    base_height: int | None
    new_width: int | None
    new_height: int | None


def _phash(img: ImageData) -> imagehash.ImageHash:
    pil = Image.open(io.BytesIO(img.image_bytes))
    w, h = pil.size
    if w < 8 or h < 8:
        raise ValueError(f"Image too small for phash: {w}x{h}")
    return imagehash.phash(pil)


def _analysis_from_score(score: float, categories: list[str]) -> str:
    if score < 0.3:
        msg = "Image replaced"
    elif score < 0.7:
        msg = "Significant visual changes"
    elif score < SIMILARITY_UNCHANGED:
        msg = "Minor visual changes"
    else:
        msg = "No visible differences"
    if "resized" in categories:
        msg += "; dimensions differ"
    return msg


def _size_categories(base: ImageData, new: ImageData) -> list[str]:
    for b, n in ((base.width, new.width), (base.height, new.height)):
        if b and n and abs(b - n) / max(b, n) > SIZE_CHANGE_RATIO:
            return ["resized"]
    return []


def compare_images(img1: ImageData, img2: ImageData) -> ImageCompareResult:
    try:
        dist = _phash(img1) - _phash(img2)
        score = round(max(0.0, 1.0 - (dist / MAX_PHASH_DISTANCE)), 4)
    except Exception:
        return ImageCompareResult(
            has_changes=True,
            similarity_score=0.0,
            analysis="Could not analyze image",
            status="compared",
            change_categories=["analysis_failed"],
            base_width=img1.width,
            base_height=img1.height,
            new_width=img2.width,
            new_height=img2.height,
        )

    categories = _size_categories(img1, img2)
    if score < 0.3:
        categories.append("replaced")
    elif score < SIMILARITY_UNCHANGED:
        categories.append("visual_change")

    categories = sorted(set(categories))
    has_changes = score < SIMILARITY_UNCHANGED or bool(categories)

    return ImageCompareResult(
        has_changes=has_changes,
        similarity_score=score,
        analysis=_analysis_from_score(score, categories),
        status="compared",
        change_categories=categories,
        base_width=img1.width,
        base_height=img1.height,
        new_width=img2.width,
        new_height=img2.height,
    )


def image_only_in_base(img: ImageData) -> ImageCompareResult:
    return ImageCompareResult(
        has_changes=True,
        similarity_score=0.0,
        analysis="Image removed from revised PDF",
        status="only_in_base",
        change_categories=["removed"],
        base_width=img.width,
        base_height=img.height,
        new_width=None,
        new_height=None,
    )


def image_only_in_new(img: ImageData) -> ImageCompareResult:
    return ImageCompareResult(
        has_changes=True,
        similarity_score=0.0,
        analysis="Image added in revised PDF",
        status="only_in_new",
        change_categories=["added"],
        base_width=None,
        base_height=None,
        new_width=img.width,
        new_height=img.height,
    )
