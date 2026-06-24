import uuid
from typing import Any

from app.models.schemas import DiffClassification, DiffSeverity
from app.services.comparison.visual import compare_visual
from app.services.rules.engine import align_blocks, compare_block_text


def _normalize_text(text: str, ignore_case: bool, ignore_whitespace: bool) -> str:
    result = text or ""
    if ignore_whitespace:
        result = " ".join(result.split())
    if ignore_case:
        result = result.lower()
    return result


def _compare_layout(ref_block: dict, inc_block: dict, tolerance_pct: float) -> dict[str, Any] | None:
    ref_bbox = ref_block.get("bbox", [])
    inc_bbox = inc_block.get("bbox", [])
    if len(ref_bbox) < 4 or len(inc_bbox) < 4:
        return None

    ref_cx = (ref_bbox[0] + ref_bbox[2]) / 2
    ref_cy = (ref_bbox[1] + ref_bbox[3]) / 2
    inc_cx = (inc_bbox[0] + inc_bbox[2]) / 2
    inc_cy = (inc_bbox[1] + inc_bbox[3]) / 2

    dx = abs(ref_cx - inc_cx)
    dy = abs(ref_cy - inc_cy)
    threshold = tolerance_pct * 5

    ref_font = ref_block.get("font", {})
    inc_font = inc_block.get("font", {})
    font_delta = abs(ref_font.get("size", 0) - inc_font.get("size", 0))

    if dx > threshold or dy > threshold or font_delta > 1.0:
        return {
            "difference_id": f"d-{uuid.uuid4().hex[:8]}",
            "layer": "layout",
            "severity": DiffSeverity.WARNING.value,
            "classification": DiffClassification.UNEXPECTED.value,
            "page": 0,
            "bbox": inc_bbox,
            "reference_value": f"pos=({ref_cx:.0f},{ref_cy:.0f}) size={ref_font.get('size')}",
            "incoming_value": f"pos=({inc_cx:.0f},{inc_cy:.0f}) size={inc_font.get('size')}",
            "description": "Layout or formatting deviation detected",
        }
    return None


def compare_local_text_and_layout(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    rules: list[dict[str, Any]],
    config: dict[str, Any],
    layers: list[str] | None = None,
) -> list[dict[str, Any]]:
    """PyMuPDF text + layout diffs (used for cross-check in hybrid pipeline)."""
    ref_pages = ref_parsed.get("pages", [])
    inc_pages = inc_parsed.get("pages", [])
    differences: list[dict[str, Any]] = []

    active_layers = layers or config.get("layers", ["text", "layout"])
    ignore_case = config.get("ignore_case", True)
    ignore_whitespace = config.get("ignore_whitespace", True)
    tolerance_pct = config.get("position_tolerance_pct", 2.0)
    normalize = lambda t: _normalize_text(t, ignore_case, ignore_whitespace)

    pairs = align_blocks(ref_pages, inc_pages)

    for ref_block, inc_block, page_num in pairs:
        if inc_block is None:
            if "text" in active_layers:
                differences.append(
                    {
                        "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                        "layer": "text",
                        "source": "local",
                        "severity": DiffSeverity.CRITICAL.value,
                        "classification": DiffClassification.UNEXPECTED.value,
                        "page": page_num,
                        "bbox": ref_block.get("bbox"),
                        "reference_value": ref_block.get("content"),
                        "incoming_value": None,
                        "description": "Content missing in incoming document",
                    }
                )
            continue

        if "text" in active_layers:
            for diff in compare_block_text(ref_block, inc_block, page_num, rules, normalize):
                diff["source"] = "local"
                differences.append(diff)

        if "layout" in active_layers:
            layout_diff = _compare_layout(ref_block, inc_block, tolerance_pct)
            if layout_diff:
                layout_diff["page"] = page_num
                layout_diff["source"] = "local"
                differences.append(layout_diff)

    return differences


def compare_documents(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    rules: list[dict[str, Any]],
    config: dict[str, Any],
    ref_bytes: bytes | None = None,
    inc_bytes: bytes | None = None,
) -> dict[str, Any]:
    differences: list[dict[str, Any]] = []

    ignore_case = config.get("ignore_case", True)
    ignore_whitespace = config.get("ignore_whitespace", True)
    layers = config.get("layers", ["text", "layout", "visual", "structural"])

    normalize = lambda t: _normalize_text(t, ignore_case, ignore_whitespace)

    if "structural" in layers:
        if ref_parsed.get("page_count") != inc_parsed.get("page_count"):
            differences.append(
                {
                    "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                    "layer": "structural",
                    "severity": DiffSeverity.CRITICAL.value,
                    "classification": DiffClassification.UNEXPECTED.value,
                    "page": 0,
                    "bbox": None,
                    "reference_value": str(ref_parsed.get("page_count")),
                    "incoming_value": str(inc_parsed.get("page_count")),
                    "description": "Page count mismatch",
                }
            )

    differences.extend(
        compare_local_text_and_layout(ref_parsed, inc_parsed, rules, config, layers=["text", "layout"])
    )

    if "visual" in layers and ref_bytes and inc_bytes:
        visual_diffs = compare_visual(ref_parsed, inc_parsed, ref_bytes, inc_bytes, config)
        differences.extend(visual_diffs)

    critical = sum(1 for d in differences if d["severity"] == DiffSeverity.CRITICAL.value)
    warning = sum(1 for d in differences if d["severity"] == DiffSeverity.WARNING.value)
    ignored = sum(1 for d in differences if d["severity"] == DiffSeverity.IGNORED.value)

    passed = critical == 0
    summary = {
        "passed": passed,
        "total_differences": len(differences),
        "critical": critical,
        "warning": warning,
        "ignored": ignored,
        "info": sum(1 for d in differences if d["severity"] == DiffSeverity.INFO.value),
    }

    return {
        "differences": differences,
        "summary": summary,
        "scores": {
            "similarity": max(0, 100 - critical * 10 - warning * 3),
            "confidence": 0.92 if passed else max(0.5, 1 - critical * 0.05),
        },
    }
