import uuid
from typing import Any, Callable

from app.models.schemas import DiffClassification, DiffSeverity
from app.services.comparison.fields import (
    block_contains_field,
    collect_field_names,
    compare_fields_layer,
)
from app.services.comparison.figures import compare_figures_layer
from app.services.comparison.tables import compare_tables_layer, point_in_table_regions
from app.services.rules.engine import (
    align_blocks,
    compare_block_text,
    dedupe_differences,
    get_zone_rules,
    _rule_matches_block,
)


def _normalize_text(text: str, ignore_case: bool, ignore_whitespace: bool) -> str:
    result = text or ""
    if ignore_whitespace:
        result = " ".join(result.split())
    if ignore_case:
        result = result.lower()
    return result


def _texts_equivalent(ref: str, inc: str, normalize: Callable[[str], str]) -> bool:
    ref_n = normalize(ref)
    inc_n = normalize(inc)
    if ref_n == inc_n:
        return True
    if ref_n in inc_n or inc_n in ref_n:
        return True
    ref_words = set(ref_n.split())
    inc_words = set(inc_n.split())
    if not ref_words or not inc_words:
        return False
    overlap = len(ref_words & inc_words) / max(len(ref_words), len(inc_words))
    return overlap >= 0.85


def _compare_layout(ref_block: dict, inc_block: dict, tolerance_pct: float, page_num: int) -> dict[str, Any] | None:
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
            "page": page_num,
            "bbox": inc_bbox,
            "reference_value": f"pos=({ref_cx:.0f},{ref_cy:.0f}) size={ref_font.get('size')}",
            "incoming_value": f"pos=({inc_cx:.0f},{inc_cy:.0f}) size={inc_font.get('size')}",
            "description": "Layout or formatting deviation detected",
        }
    return None


def _is_fragment_of_page_content(content: str, page_blocks: list[dict[str, Any]], normalize: Callable[[str], str]) -> bool:
    needle = normalize(content)
    if not needle or len(needle) > 60:
        return False
    for block in page_blocks:
        hay = normalize(block.get("content") or "")
        if len(hay) <= len(needle):
            continue
        if needle in hay:
            return True
    return False


def _is_split_label_equivalent(
    content: str,
    page_num: int,
    ref_pages: list[dict[str, Any]],
    inc_blocks_by_page: dict[int, list[dict[str, Any]]],
    normalize: Callable[[str], str],
) -> bool:
    ref_page = next((p for p in ref_pages if p["page_number"] == page_num), None)
    if not ref_page:
        return False
    inc_blocks = inc_blocks_by_page.get(page_num, [])
    for ref_block in ref_page.get("blocks", []):
        ref_content = ref_block.get("content") or ""
        if not ref_content.strip():
            continue
        for inc_block in inc_blocks:
            combined = f"{content} {inc_block.get('content') or ''}".strip()
            if _texts_equivalent(ref_content, combined, normalize):
                return True
    return False


def _should_skip_residual_block(
    block: dict[str, Any],
    page_num: int,
    field_names: list[str],
    ref_tables: list[dict[str, Any]],
    inc_tables: list[dict[str, Any]],
    rules: list[dict[str, Any]],
) -> bool:
    content = (block.get("content") or "").strip()
    if not content:
        return True
    if block_contains_field(content, field_names):
        return True
    if point_in_table_regions(block.get("bbox") or [], ref_tables, page_num):
        return True
    if point_in_table_regions(block.get("bbox") or [], inc_tables, page_num):
        return True
    for zone in get_zone_rules(rules):
        if _rule_matches_block(zone, block, page_num):
            return True
    return False


def _compare_residual_blocks(
    ref_pages: list[dict[str, Any]],
    inc_pages: list[dict[str, Any]],
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    rules: list[dict[str, Any]],
    normalize: Callable[[str], str],
    layers: list[str],
    tolerance_pct: float,
    field_names: list[str],
) -> list[dict[str, Any]]:
    differences: list[dict[str, Any]] = []
    ref_tables = ref_parsed.get("tables") or []
    inc_tables = inc_parsed.get("tables") or []

    pairs, unmatched_incoming = align_blocks(ref_pages, inc_pages)
    inc_blocks_by_page: dict[int, list[dict[str, Any]]] = {}
    for page in inc_pages:
        inc_blocks_by_page[page["page_number"]] = [
            b for b in page.get("blocks", []) if b.get("type") == "text"
        ]

    for ref_block, inc_block, page_num in pairs:
        if _should_skip_residual_block(ref_block, page_num, field_names, ref_tables, inc_tables, rules):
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

        if "text" in layers:
            ref_content = ref_block.get("content", "")
            inc_content = inc_block.get("content", "")
            if not _texts_equivalent(ref_content, inc_content, normalize):
                differences.extend(
                    compare_block_text(ref_block, inc_block, page_num, rules, normalize)
                )

        if "layout" in layers:
            layout_diff = _compare_layout(ref_block, inc_block, tolerance_pct, page_num)
            if layout_diff:
                differences.append(layout_diff)

    for inc_block, page_num in unmatched_incoming:
        if _should_skip_residual_block(inc_block, page_num, field_names, ref_tables, inc_tables, rules):
            continue
        content = (inc_block.get("content") or "").strip()
        if not content:
            continue
        if _is_fragment_of_page_content(content, inc_blocks_by_page.get(page_num, []), normalize):
            continue
        if _is_split_label_equivalent(content, page_num, ref_pages, inc_blocks_by_page, normalize):
            continue
        if any(
            _texts_equivalent(content, (ref_block.get("content") or ""), normalize)
            for ref_block, inc_match, pnum in pairs
            if inc_match is None and pnum == page_num
        ):
            continue
        differences.append(
            {
                "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                "layer": "text",
                "severity": DiffSeverity.CRITICAL.value,
                "classification": DiffClassification.UNEXPECTED.value,
                "page": page_num,
                "bbox": inc_block.get("bbox"),
                "reference_value": None,
                "incoming_value": inc_block.get("content"),
                "description": "Content added in incoming document",
            }
        )

    return differences


def _compute_scores(differences: list[dict[str, Any]], checks: int) -> dict[str, Any]:
    critical = sum(1 for d in differences if d["severity"] == DiffSeverity.CRITICAL.value)
    warning = sum(1 for d in differences if d["severity"] == DiffSeverity.WARNING.value)
    unexpected_critical = sum(
        1
        for d in differences
        if d["severity"] == DiffSeverity.CRITICAL.value
        and d.get("classification") == DiffClassification.UNEXPECTED.value
    )
    passed = critical == 0
    denominator = max(checks, unexpected_critical, 1)
    similarity = 100 if passed else max(0, round(100 * (1 - unexpected_critical / denominator)))
    confidence = 0.95 if passed else max(0.5, 1 - unexpected_critical * 0.08)
    return {
        "similarity": similarity,
        "confidence": round(confidence, 2),
        "critical": critical,
        "warning": warning,
    }


def compare_documents(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    rules: list[dict[str, Any]],
    config: dict[str, Any],
) -> dict[str, Any]:
    ref_pages = ref_parsed.get("pages", [])
    inc_pages = inc_parsed.get("pages", [])
    differences: list[dict[str, Any]] = []

    ignore_case = config.get("ignore_case", False)
    ignore_whitespace = config.get("ignore_whitespace", False)
    tolerance_pct = config.get("position_tolerance_pct", 0.5)
    layers = config.get("layers", ["text", "layout", "structural"])

    normalize = lambda t: _normalize_text(t, ignore_case, ignore_whitespace)
    field_names = collect_field_names(ref_parsed, inc_parsed, rules)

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

    field_diffs = compare_fields_layer(ref_parsed, inc_parsed, rules, normalize)
    table_diffs = compare_tables_layer(ref_parsed, inc_parsed, normalize)
    figure_diffs = (
        compare_figures_layer(
            ref_parsed,
            inc_parsed,
            rules,
            tolerance_pct,
            ref_assets_dir=config.get("ref_figure_assets_dir"),
            inc_assets_dir=config.get("inc_figure_assets_dir"),
        )
        if "visual" in layers
        else []
    )
    residual_diffs = _compare_residual_blocks(
        ref_pages,
        inc_pages,
        ref_parsed,
        inc_parsed,
        rules,
        normalize,
        layers,
        tolerance_pct,
        field_names,
    )

    differences.extend(field_diffs)
    differences.extend(table_diffs)
    differences.extend(figure_diffs)
    differences.extend(residual_diffs)
    differences = dedupe_differences(differences)

    critical = sum(1 for d in differences if d["severity"] == DiffSeverity.CRITICAL.value)
    warning = sum(1 for d in differences if d["severity"] == DiffSeverity.WARNING.value)
    ignored = sum(1 for d in differences if d["severity"] == DiffSeverity.IGNORED.value)
    required_violations = sum(
        1 for d in differences if d.get("classification") == DiffClassification.MISSING_REQUIRED.value
    )
    pattern_violations = sum(
        1 for d in differences if d.get("classification") == DiffClassification.PATTERN_MISMATCH.value
    )
    passed = critical == 0

    checks = len(field_names) + len(table_diffs) + len(figure_diffs) + len(residual_diffs) + len(field_diffs)
    scores = _compute_scores(differences, checks)

    summary = {
        "passed": passed,
        "total_differences": len(differences),
        "critical": critical,
        "warning": warning,
        "ignored": ignored,
        "required_violations": required_violations,
        "pattern_violations": pattern_violations,
        "info": sum(1 for d in differences if d["severity"] == DiffSeverity.INFO.value),
        "field_checks": len(field_names),
        "table_diffs": len(table_diffs),
        "visual_diffs": len(figure_diffs),
    }

    return {
        "differences": differences,
        "summary": summary,
        "scores": {
            "similarity": scores["similarity"],
            "confidence": scores["confidence"],
        },
    }
