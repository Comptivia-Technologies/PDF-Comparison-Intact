import uuid
from typing import Any

from app.models.schemas import DiffClassification, DiffSeverity
from app.services.comparison.visual import compare_visual
from app.services.rules.engine import align_blocks, build_ignored_block_ids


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


def compare_documents(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    rules: list[dict[str, Any]],
    config: dict[str, Any],
    ref_bytes: bytes | None = None,
    inc_bytes: bytes | None = None,
) -> dict[str, Any]:
    ref_pages = ref_parsed.get("pages", [])
    inc_pages = inc_parsed.get("pages", [])
    differences: list[dict[str, Any]] = []

    ignore_case = config.get("ignore_case", True)
    ignore_whitespace = config.get("ignore_whitespace", True)
    tolerance_pct = config.get("position_tolerance_pct", 2.0)
    layers = config.get("layers", ["text", "layout", "visual", "structural"])

    ref_ignored = build_ignored_block_ids(ref_pages, rules)
    inc_ignored = build_ignored_block_ids(inc_pages, rules)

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

    pairs = align_blocks(ref_pages, inc_pages)

    for ref_block, inc_block, page_num in pairs:
        if ref_block["id"] in ref_ignored or (inc_block and inc_block["id"] in inc_ignored):
            rule = ref_ignored.get(ref_block["id"]) or (inc_block and inc_ignored.get(inc_block["id"]))
            if inc_block and ref_block.get("content") != inc_block.get("content"):
                differences.append(
                    {
                        "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                        "layer": "text",
                        "severity": DiffSeverity.IGNORED.value,
                        "classification": DiffClassification.EXPECTED_DYNAMIC.value,
                        "page": page_num,
                        "bbox": inc_block.get("bbox"),
                        "reference_value": ref_block.get("content"),
                        "incoming_value": inc_block.get("content"),
                        "matched_rule": {
                            "rule_type": rule.get("rule_type") if rule else None,
                            "pattern": rule.get("pattern") or rule.get("label") if rule else None,
                        },
                        "description": "Expected dynamic field change (ignored)",
                    }
                )
            continue

        if inc_block is None:
            differences.append(
                {
                    "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                    "layer": "text",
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

        ref_text = _normalize_text(ref_block.get("content", ""), ignore_case, ignore_whitespace)
        inc_text = _normalize_text(inc_block.get("content", ""), ignore_case, ignore_whitespace)

        if "text" in layers and ref_text != inc_text:
            differences.append(
                {
                    "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                    "layer": "text",
                    "severity": DiffSeverity.CRITICAL.value,
                    "classification": DiffClassification.UNEXPECTED.value,
                    "page": page_num,
                    "bbox": inc_block.get("bbox"),
                    "reference_value": ref_block.get("content"),
                    "incoming_value": inc_block.get("content"),
                    "description": "Unexpected text change",
                }
            )

        if "layout" in layers:
            layout_diff = _compare_layout(ref_block, inc_block, tolerance_pct)
            if layout_diff:
                layout_diff["page"] = page_num
                differences.append(layout_diff)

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
