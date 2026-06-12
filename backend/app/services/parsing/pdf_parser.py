import re
import uuid
from typing import Any

import fitz


def parse_pdf(content: bytes, use_ocr: bool = False) -> dict[str, Any]:
    doc = fitz.open(stream=content, filetype="pdf")
    pages = []
    for page_num, page in enumerate(doc, start=1):
        blocks_raw = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
        blocks = []
        for block in blocks_raw:
            if block.get("type") != 0:
                continue
            text_parts = []
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text_parts.append(span.get("text", ""))
            content_text = " ".join(text_parts).strip()
            if not content_text:
                continue
            bbox = block.get("bbox", [0, 0, 0, 0])
            font_info = {}
            if block.get("lines") and block["lines"][0].get("spans"):
                span = block["lines"][0]["spans"][0]
                font_info = {
                    "family": span.get("font", ""),
                    "size": round(span.get("size", 0), 1),
                    "weight": "bold" if "bold" in span.get("font", "").lower() else "normal",
                }
            blocks.append(
                {
                    "id": f"b{uuid.uuid4().hex[:8]}",
                    "type": "text",
                    "bbox": list(bbox),
                    "content": content_text,
                    "font": font_info,
                }
            )

        images = []
        for img_index, img in enumerate(page.get_images(full=True)):
            xref = img[0]
            rects = page.get_image_rects(xref)
            for rect_idx, rect in enumerate(rects):
                images.append(
                    {
                        "id": f"img{page_num}_{img_index}_{rect_idx}",
                        "type": "image",
                        "bbox": [rect.x0, rect.y0, rect.x1, rect.y1],
                        "xref": xref,
                        "content": "",
                    }
                )

        pages.append(
            {
                "page_number": page_num,
                "width": page.rect.width,
                "height": page.rect.height,
                "blocks": blocks + images,
            }
        )

    page_count = len(pages)
    doc.close()
    return {"page_count": page_count, "pages": pages}


def render_page_thumbnail(content: bytes, page_number: int = 1, zoom: float = 0.5) -> bytes:
    doc = fitz.open(stream=content, filetype="pdf")
    page = doc[page_number - 1]
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img_bytes = pix.tobytes("png")
    doc.close()
    return img_bytes


def render_page_with_overlays(
    content: bytes,
    page_number: int,
    differences: list[dict[str, Any]],
    zoom: float = 1.0,
) -> bytes:
    doc = fitz.open(stream=content, filetype="pdf")
    page = doc[page_number - 1]
    mat = fitz.Matrix(zoom, zoom)

    for diff in differences:
        if diff.get("page") != page_number or not diff.get("bbox"):
            continue
        bbox = diff["bbox"]
        severity = diff.get("severity", "warning")
        colors = {
            "critical": (0.9, 0.2, 0.2),
            "warning": (0.95, 0.6, 0.1),
            "ignored": (0.5, 0.5, 0.5),
            "info": (0.2, 0.5, 0.9),
        }
        color = colors.get(severity, (0.9, 0.6, 0.1))
        rect = fitz.Rect(bbox[0], bbox[1], bbox[2], bbox[3])
        page.draw_rect(rect, color=color, width=1.5, overlay=True)

    pix = page.get_pixmap(matrix=mat, alpha=False)
    img_bytes = pix.tobytes("png")
    doc.close()
    return img_bytes
