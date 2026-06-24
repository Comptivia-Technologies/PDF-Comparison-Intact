import uuid
from statistics import median
from typing import Any

import fitz


def _cluster_line_words(line_words: list[tuple]) -> list[list[tuple]]:
    """Split words on a line into clusters when horizontal gap exceeds a threshold."""
    if not line_words:
        return []
    if len(line_words) == 1:
        return [line_words]

    gaps = [line_words[i + 1][0] - line_words[i][2] for i in range(len(line_words) - 1)]
    positive = [g for g in gaps if g >= 0]
    if not positive:
        return [line_words]

    med = median(positive)
    threshold = max(8.0, med * 2.5 if med > 0 else 12.0)

    clusters: list[list[tuple]] = [[line_words[0]]]
    for i in range(1, len(line_words)):
        gap = line_words[i][0] - line_words[i - 1][2]
        if gap > threshold:
            clusters.append([])
        clusters[-1].append(line_words[i])
    return clusters


def _same_row(bbox_a: list[float], bbox_b: list[float], tolerance: float = 4.0) -> bool:
    if len(bbox_a) < 4 or len(bbox_b) < 4:
        return False
    return abs(bbox_a[1] - bbox_b[1]) <= tolerance and abs(bbox_a[3] - bbox_b[3]) <= tolerance


def _merge_row_blocks(line_blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge blocks that share a row (similar y) into one left-to-right block."""
    if not line_blocks:
        return []

    sorted_blocks = sorted(line_blocks, key=lambda b: (b["bbox"][1], b["bbox"][0]))
    rows: list[list[dict[str, Any]]] = []

    for block in sorted_blocks:
        placed = False
        for row in rows:
            if _same_row(block["bbox"], row[0]["bbox"]):
                row.append(block)
                placed = True
                break
        if not placed:
            rows.append([block])

    merged: list[dict[str, Any]] = []
    for row in rows:
        row.sort(key=lambda b: b["bbox"][0])
        content = "  ".join(b["content"] for b in row if b.get("content"))
        if not content:
            continue
        all_words: list[dict[str, Any]] = []
        segments: list[dict[str, Any]] = []
        for b in row:
            all_words.extend(b.get("words", []))
            segments.extend(b.get("segments", []))
        bbox = [
            min(b["bbox"][0] for b in row),
            min(b["bbox"][1] for b in row),
            max(b["bbox"][2] for b in row),
            max(b["bbox"][3] for b in row),
        ]
        merged.append(
            {
                "id": f"b{uuid.uuid4().hex[:8]}",
                "type": "text",
                "bbox": bbox,
                "content": content,
                "words": all_words,
                "segments": segments,
                "font": row[0].get("font", {}),
            }
        )
    return merged


def _extract_text_blocks(page: fitz.Page, page_num: int) -> list[dict[str, Any]]:
    """Build one text block per line, joining gap-clusters with double spaces."""
    raw_words = page.get_text("words", flags=fitz.TEXT_PRESERVE_WHITESPACE)
    if not raw_words:
        return []

    lines: dict[tuple[int, int], list[tuple]] = {}
    for word in raw_words:
        key = (word[5], word[6])
        lines.setdefault(key, []).append(word)

    blocks: list[dict[str, Any]] = []
    for key in sorted(lines.keys()):
        line_words = sorted(lines[key], key=lambda w: (w[0], w[1]))
        clusters = _cluster_line_words(line_words)
        if not clusters:
            continue

        segment_texts = [" ".join(w[4] for w in cluster).strip() for cluster in clusters]
        segment_texts = [s for s in segment_texts if s]
        if not segment_texts:
            continue

        content = "  ".join(segment_texts)
        all_words = [w for cluster in clusters for w in cluster]
        bbox = [
            min(w[0] for w in all_words),
            min(w[1] for w in all_words),
            max(w[2] for w in all_words),
            max(w[3] for w in all_words),
        ]
        segments = []
        for cluster in clusters:
            seg_text = " ".join(w[4] for w in cluster).strip()
            if not seg_text:
                continue
            segments.append(
                {
                    "text": seg_text,
                    "bbox": [
                        min(w[0] for w in cluster),
                        min(w[1] for w in cluster),
                        max(w[2] for w in cluster),
                        max(w[3] for w in cluster),
                    ],
                }
            )

        font_info: dict[str, Any] = {}
        blocks.append(
            {
                "id": f"b{uuid.uuid4().hex[:8]}",
                "type": "text",
                "bbox": bbox,
                "content": content,
                "words": [{"text": w[4], "bbox": [w[0], w[1], w[2], w[3]]} for w in all_words],
                "segments": segments,
                "font": font_info,
            }
        )

    return _merge_row_blocks(blocks)


def pdf_page_count(content: bytes) -> int:
    doc = fitz.open(stream=content, filetype="pdf")
    try:
        return len(doc)
    finally:
        doc.close()


def pdf_page_size(content: bytes, page_number: int = 1) -> tuple[float, float]:
    doc = fitz.open(stream=content, filetype="pdf")
    try:
        page = doc[page_number - 1]
        return float(page.rect.width), float(page.rect.height)
    finally:
        doc.close()


def parse_pdf(content: bytes, use_ocr: bool = False) -> dict[str, Any]:
    doc = fitz.open(stream=content, filetype="pdf")
    pages = []
    for page_num, page in enumerate(doc, start=1):
        blocks = _extract_text_blocks(page, page_num)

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


def render_page_thumbnail(content: bytes, page_number: int = 1, zoom: float = 1.0) -> bytes:
    zoom = max(0.5, min(2.5, zoom))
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
    zoom: float = 1.5,
) -> bytes:
    zoom = max(0.5, min(2.5, zoom))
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
