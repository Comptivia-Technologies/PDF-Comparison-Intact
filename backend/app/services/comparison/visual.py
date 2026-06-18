import io
import uuid
from typing import Any

import fitz
import imagehash
import numpy as np
from PIL import Image

from app.models.schemas import DiffClassification, DiffSeverity


def _bbox_center(bbox: list[float]) -> tuple[float, float]:
    return ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)


def _bbox_area(bbox: list[float]) -> float:
    return max(0, bbox[2] - bbox[0]) * max(0, bbox[3] - bbox[1])


def _bbox_iou(a: list[float], b: list[float]) -> float:
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    if inter == 0:
        return 0.0
    union = _bbox_area(a) + _bbox_area(b) - inter
    return inter / union if union > 0 else 0.0


def _clip_pixmap(pdf_bytes: bytes, page_number: int, bbox: list[float], zoom: float = 2.0) -> Image.Image:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[page_number - 1]
    rect = fitz.Rect(bbox[0], bbox[1], bbox[2], bbox[3])
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, clip=rect, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    doc.close()
    return img


def _render_page_image(pdf_bytes: bytes, page_number: int, zoom: float = 1.0) -> Image.Image:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[page_number - 1]
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    doc.close()
    return img


def _extract_embedded_image(pdf_bytes: bytes, xref: int) -> Image.Image | None:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        info = doc.extract_image(xref)
        return Image.open(io.BytesIO(info["image"])).convert("RGB")
    except Exception:
        return None
    finally:
        doc.close()


def _resize_to_match(a: Image.Image, b: Image.Image) -> tuple[Image.Image, Image.Image]:
    if a.size == b.size:
        return a, b
    target = (min(a.width, b.width), min(a.height, b.height))
    if target[0] < 1 or target[1] < 1:
        return a, b
    return a.resize(target, Image.Resampling.LANCZOS), b.resize(target, Image.Resampling.LANCZOS)


def _pixel_similarity(a: Image.Image, b: Image.Image) -> float:
    a, b = _resize_to_match(a, b)
    arr_a = np.asarray(a.convert("L"), dtype=np.float32)
    arr_b = np.asarray(b.convert("L"), dtype=np.float32)
    if arr_a.shape != arr_b.shape or arr_a.size == 0:
        return 0.0
    mse = np.mean((arr_a - arr_b) ** 2)
    if mse == 0:
        return 1.0
    return max(0.0, 1.0 - mse / (255.0**2))


def _phash_distance(a: Image.Image, b: Image.Image) -> int:
    a, b = _resize_to_match(a, b)
    try:
        return int(imagehash.phash(a) - imagehash.phash(b))
    except Exception:
        return 999


def _compare_image_pair(
    ref_img: Image.Image,
    inc_img: Image.Image,
    ssim_threshold: float,
    phash_max_distance: int,
) -> dict[str, Any]:
    pixel_sim = _pixel_similarity(ref_img, inc_img)
    phash_dist = _phash_distance(ref_img, inc_img)
    match = pixel_sim >= ssim_threshold and phash_dist <= phash_max_distance
    return {
        "match": match,
        "pixel_similarity": round(pixel_sim, 4),
        "phash_distance": phash_dist,
    }


def _make_visual_diff(
    page_num: int,
    bbox: list[float] | None,
    description: str,
    reference_value: str,
    incoming_value: str,
    severity: str = DiffSeverity.CRITICAL.value,
) -> dict[str, Any]:
    return {
        "difference_id": f"d-{uuid.uuid4().hex[:8]}",
        "layer": "visual",
        "severity": severity,
        "classification": DiffClassification.UNEXPECTED.value,
        "page": page_num,
        "bbox": bbox,
        "reference_value": reference_value,
        "incoming_value": incoming_value,
        "description": description,
    }


def _append_region_diff_if_mismatch(
    differences: list[dict[str, Any]],
    page_num: int,
    bbox: list[float],
    ref_bytes: bytes,
    inc_bytes: bytes,
    zoom: float,
    ssim_threshold: float,
    phash_max: int,
    description: str,
    severity: str = DiffSeverity.CRITICAL.value,
) -> None:
    ref_img = _clip_pixmap(ref_bytes, page_num, bbox, zoom=zoom)
    inc_img = _clip_pixmap(inc_bytes, page_num, bbox, zoom=zoom)
    result = _compare_image_pair(ref_img, inc_img, ssim_threshold, phash_max)
    if not result["match"]:
        metric = f"similarity={result['pixel_similarity']}, phash_dist={result['phash_distance']}"
        differences.append(
            _make_visual_diff(page_num, bbox, description, metric, metric, severity=severity)
        )


def _get_image_blocks(page: dict[str, Any]) -> list[dict[str, Any]]:
    return [b for b in page.get("blocks", []) if b.get("type") == "image"]


def _align_image_blocks(
    ref_images: list[dict[str, Any]],
    inc_images: list[dict[str, Any]],
    max_center_dist: float = 80,
) -> tuple[list[tuple[dict, dict]], list[dict], list[dict]]:
    pairs: list[tuple[dict, dict]] = []
    used_inc: set[str] = set()

    for ref_img in ref_images:
        ref_center = _bbox_center(ref_img["bbox"])
        best = None
        best_score = -1.0
        for inc_img in inc_images:
            if inc_img["id"] in used_inc:
                continue
            iou = _bbox_iou(ref_img["bbox"], inc_img["bbox"])
            inc_center = _bbox_center(inc_img["bbox"])
            dist = ((ref_center[0] - inc_center[0]) ** 2 + (ref_center[1] - inc_center[1]) ** 2) ** 0.5
            if dist > max_center_dist and iou < 0.1:
                continue
            score = iou + (1.0 / (1.0 + dist))
            if score > best_score:
                best_score = score
                best = inc_img
        if best and best_score > 0:
            used_inc.add(best["id"])
            pairs.append((ref_img, best))

    unmatched_ref = [r for r in ref_images if r["id"] not in {p[0]["id"] for p in pairs}]
    unmatched_inc = [i for i in inc_images if i["id"] not in used_inc]
    return pairs, unmatched_ref, unmatched_inc


def compare_visual(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    ref_bytes: bytes,
    inc_bytes: bytes,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    differences: list[dict[str, Any]] = []
    ssim_threshold = float(config.get("ssim_threshold", 0.99))
    phash_max = int(config.get("phash_max_distance", 4))
    compare_page_background = config.get("compare_page_background", True)
    compare_watermark_band = config.get("compare_watermark_band", True)
    watermark_y0 = float(config.get("watermark_band_y_start_pct", 0.25))
    watermark_y1 = float(config.get("watermark_band_y_end_pct", 0.75))
    page_zoom = float(config.get("page_render_zoom", 1.25))
    region_zoom = float(config.get("region_render_zoom", 1.5))

    ref_pages = {p["page_number"]: p for p in ref_parsed.get("pages", [])}
    inc_pages = {p["page_number"]: p for p in inc_parsed.get("pages", [])}

    for page_num in sorted(set(ref_pages) & set(inc_pages)):
        ref_page = ref_pages[page_num]
        inc_page = inc_pages[page_num]
        page_w = ref_page.get("width", 595)
        page_h = ref_page.get("height", 842)
        ref_images = _get_image_blocks(ref_page)
        inc_images = _get_image_blocks(inc_page)

        pairs, missing_ref, extra_inc = _align_image_blocks(ref_images, inc_images)

        for ref_img, inc_img in pairs:
            ref_xref = ref_img.get("xref")
            inc_xref = inc_img.get("xref")

            if ref_xref and inc_xref:
                ref_pil = _extract_embedded_image(ref_bytes, ref_xref)
                inc_pil = _extract_embedded_image(inc_bytes, inc_xref)
            else:
                ref_pil = inc_pil = None

            if ref_pil is None or inc_pil is None:
                ref_pil = _clip_pixmap(ref_bytes, page_num, ref_img["bbox"])
                inc_pil = _clip_pixmap(inc_bytes, page_num, inc_img["bbox"])

            result = _compare_image_pair(ref_pil, inc_pil, ssim_threshold, phash_max)
            if not result["match"]:
                differences.append(
                    _make_visual_diff(
                        page_num,
                        inc_img["bbox"],
                        "Logo or embedded image mismatch",
                        f"similarity={result['pixel_similarity']}, phash_dist={result['phash_distance']}",
                        f"similarity={result['pixel_similarity']}, phash_dist={result['phash_distance']}",
                    )
                )

        for ref_img in missing_ref:
            differences.append(
                _make_visual_diff(
                    page_num,
                    ref_img["bbox"],
                    "Logo or embedded image missing from incoming document",
                    "present in template",
                    "missing in incoming",
                )
            )

        for inc_img in extra_inc:
            differences.append(
                _make_visual_diff(
                    page_num,
                    inc_img["bbox"],
                    "Logo or graphic added - not present in template",
                    "not in template",
                    "present in incoming",
                )
            )

        header_bbox = [0, 0, page_w, min(page_h * 0.18, 160)]
        _append_region_diff_if_mismatch(
            differences,
            page_num,
            header_bbox,
            ref_bytes,
            inc_bytes,
            region_zoom,
            ssim_threshold,
            phash_max,
            "Logo or header graphics mismatch",
        )

        if compare_watermark_band:
            watermark_bbox = [0, page_h * watermark_y0, page_w, page_h * watermark_y1]
            _append_region_diff_if_mismatch(
                differences,
                page_num,
                watermark_bbox,
                ref_bytes,
                inc_bytes,
                region_zoom,
                ssim_threshold,
                phash_max,
                "Watermark or background graphics mismatch",
            )

        if compare_page_background:
            ref_page_img = _render_page_image(ref_bytes, page_num, zoom=page_zoom)
            inc_page_img = _render_page_image(inc_bytes, page_num, zoom=page_zoom)
            page_sim = _pixel_similarity(ref_page_img, inc_page_img)
            phash_dist = _phash_distance(ref_page_img, inc_page_img)

            if page_sim < ssim_threshold or phash_dist > phash_max:
                page_bbox = [0, 0, page_w, page_h]
                severity = (
                    DiffSeverity.CRITICAL.value
                    if page_sim < ssim_threshold * 0.95
                    else DiffSeverity.WARNING.value
                )
                differences.append(
                    _make_visual_diff(
                        page_num,
                        page_bbox,
                        "Page background or graphics mismatch",
                        f"page_similarity={round(page_sim, 4)}, phash_dist={phash_dist}",
                        f"page_similarity={round(page_sim, 4)}, phash_dist={phash_dist}",
                        severity=severity,
                    )
                )

    return differences
