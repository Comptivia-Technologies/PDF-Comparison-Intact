from __future__ import annotations

import io
import logging
from dataclasses import dataclass

import fitz  # PyMuPDF
from PIL import Image

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ImageData:
    page: int
    index: int
    width: int
    height: int
    image_bytes: bytes
    bbox: tuple[float, float, float, float]
    page_width: float
    page_height: float
    source: str = "embedded"  # "embedded" | "page_render"


# DPI for full-page fallback when a page has no extractable embedded images.
_PAGE_RENDER_DPI = 120


def _to_png_bytes(raw: bytes) -> bytes | None:
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGBA")
        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()
    except Exception:
        return None


def _bbox_for_xref(page: fitz.Page, xref: int) -> tuple[float, float, float, float]:
    try:
        rects = page.get_image_rects(xref)
        if rects:
            r = rects[0]
            return (float(r.x0), float(r.y0), float(r.x1), float(r.y1))
    except Exception:
        pass
    return (0.0, 0.0, 0.0, 0.0)


def extract_images(pdf_path: str) -> dict[int, list[ImageData]]:
    """Returns {page_number: [ImageData, ...]} for each page with embedded images."""
    result: dict[int, list[ImageData]] = {}
    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        raise ValueError("Invalid or unreadable PDF") from e

    try:
        for page_no in range(doc.page_count):
            page = doc.load_page(page_no)
            pw, ph = float(page.rect.width), float(page.rect.height)
            page_images: list[ImageData] = []
            seen_xrefs: set[int] = set()
            img_index = 0

            for img in page.get_images(full=True):
                xref = img[0]
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)

                try:
                    extracted = doc.extract_image(xref)
                except Exception:
                    logger.warning("Failed to extract image xref=%s page=%s", xref, page_no + 1)
                    continue

                raw = extracted.get("image")
                if not raw:
                    continue

                png_bytes = _to_png_bytes(raw)
                if not png_bytes:
                    logger.warning("Failed to convert image to PNG xref=%s page=%s", xref, page_no + 1)
                    continue

                w = int(extracted.get("width") or 0)
                h = int(extracted.get("height") or 0)
                bbox = _bbox_for_xref(page, xref)

                page_images.append(
                    ImageData(
                        page=page_no + 1,
                        index=img_index,
                        width=w,
                        height=h,
                        image_bytes=png_bytes,
                        bbox=bbox,
                        page_width=pw,
                        page_height=ph,
                        source="embedded",
                    )
                )
                img_index += 1

            if not page_images:
                rendered = _page_render_image(page, page_no + 1, pw, ph)
                if rendered is not None:
                    page_images.append(rendered)

            if page_images:
                result[page_no + 1] = page_images
    finally:
        doc.close()

    return result


def _page_render_image(page: fitz.Page, page_no: int, pw: float, ph: float) -> ImageData | None:
    """Rasterize the full page when no embedded images exist (vectors, text-only logos)."""
    try:
        pix = page.get_pixmap(dpi=_PAGE_RENDER_DPI, alpha=False)
        png_bytes = pix.tobytes("png")
        if not png_bytes:
            return None
        return ImageData(
            page=page_no,
            index=0,
            width=int(pix.width),
            height=int(pix.height),
            image_bytes=png_bytes,
            bbox=(0.0, 0.0, pw, ph),
            page_width=pw,
            page_height=ph,
            source="page_render",
        )
    except Exception:
        logger.warning("Failed to render page %s as image", page_no)
        return None


def extract_images_with_fallback(pdf_path: str) -> dict[int, list[ImageData]]:
    """Extract embedded images; rasterize pages that have none."""
    return extract_images(pdf_path)
