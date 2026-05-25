from __future__ import annotations

import io
import logging

from PIL import Image

from app.services.image_extractor import ImageData

logger = logging.getLogger(__name__)

HEURISTIC_COUNT = 5
_MAX_ANALYSIS_EDGE = 512


def _open_pil(img: ImageData) -> Image.Image | None:
    try:
        pil = Image.open(io.BytesIO(img.image_bytes))
        pil.load()
        return pil
    except Exception:
        logger.warning("logo_detector: could not open image page=%s index=%s", img.page, img.index)
        return None


def _downscale(pil: Image.Image) -> Image.Image:
    w, h = pil.size
    edge = max(w, h)
    if edge <= _MAX_ANALYSIS_EDGE:
        return pil
    scale = _MAX_ANALYSIS_EDGE / edge
    return pil.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)


def _size_ok(img: ImageData) -> bool:
    return img.width < 400 and img.height < 300


def _high_transparency(pil: Image.Image) -> bool:
    if pil.mode != "RGBA":
        return False
    alpha = pil.getchannel("A")
    data = list(alpha.getdata())
    if not data:
        return False
    transparent = sum(1 for p in data if p < 16)
    return transparent / len(data) >= 0.15


def _near_top_or_corner(img: ImageData) -> bool:
    x0, y0, x1, y1 = img.bbox
    ph, pw = img.page_height, img.page_width
    if ph <= 0 or pw <= 0:
        return False
    near_top = y0 < 0.2 * ph
    margin = 0.12
    in_corner = (
        (x0 < margin * pw and y0 < margin * ph)
        or (x1 > (1 - margin) * pw and y0 < margin * ph)
        or (x0 < margin * pw and y1 > (1 - margin) * ph)
        or (x1 > (1 - margin) * pw and y1 > (1 - margin) * ph)
    )
    return near_top or in_corner


def _flat_color(pil: Image.Image) -> bool:
    rgb = pil.convert("RGB")
    small = rgb.resize((max(1, rgb.width // 4), max(1, rgb.height // 4)))
    pixels = list(small.getdata())
    unique = len(set(pixels))
    return unique / max(len(pixels), 1) < 0.35


def _aspect_ok(img: ImageData) -> bool:
    if img.height == 0:
        return False
    ratio = img.width / img.height
    return 0.2 <= ratio <= 5.0


def _heuristic_flags(img: ImageData) -> list[bool]:
    pil = _open_pil(img)
    if pil is None:
        return [False] * HEURISTIC_COUNT
    small = _downscale(pil)
    return [
        _size_ok(img),
        _high_transparency(small),
        _near_top_or_corner(img),
        _flat_color(small),
        _aspect_ok(img),
    ]


def logo_confidence(img: ImageData) -> float:
    flags = _heuristic_flags(img)
    return round(sum(flags) / HEURISTIC_COUNT, 3)


def is_logo(img: ImageData) -> bool:
    return sum(_heuristic_flags(img)) >= 2


def logo_metrics(img: ImageData) -> tuple[bool, float]:
    """Single-pass logo detection; safe on corrupt or huge images."""
    try:
        flags = _heuristic_flags(img)
        return sum(flags) >= 2, round(sum(flags) / HEURISTIC_COUNT, 3)
    except Exception:
        logger.warning("logo_detector failed page=%s index=%s", img.page, img.index)
        return False, 0.0
