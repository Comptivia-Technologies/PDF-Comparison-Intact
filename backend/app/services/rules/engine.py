import re
import uuid
from typing import Any


def _bbox_center(bbox: list[float]) -> tuple[float, float]:
    if len(bbox) == 4:
        x0, y0, x1, y1 = bbox
        if x1 > x0 and y1 > y0 and (x1 - x0) < 2000:
            return ((x0 + x1) / 2, (y0 + y1) / 2)
        return (x0 + bbox[2] / 2, y1 + bbox[3] / 2)
    return (0, 0)


def _point_in_region(point: tuple[float, float], region: list[float], page_width: float, page_height: float) -> bool:
    cx, cy = point
    x, y, w, h = region
    if w <= 1 and h <= 1:
        x, y, w, h = x * page_width, y * page_height, w * page_width, h * page_height
    return x <= cx <= x + w and y <= cy <= y + h


def _find_label_blocks(pages: list[dict[str, Any]], label: str) -> list[dict[str, Any]]:
    label_lower = label.lower().strip()
    matches = []
    for page in pages:
        for block in page.get("blocks", []):
            if block.get("type") != "text":
                continue
            content = block.get("content", "").lower().strip().rstrip(":")
            if label_lower in content or content in label_lower:
                matches.append({**block, "page_number": page["page_number"]})
    return matches


def _find_value_near_label(
    pages: list[dict[str, Any]], label_block: dict[str, Any], max_distance: float = 200
) -> list[dict[str, Any]]:
    page_num = label_block["page_number"]
    page = next(p for p in pages if p["page_number"] == page_num)
    lb = label_block["bbox"]
    lx = (lb[0] + lb[2]) / 2 if len(lb) == 4 else lb[0]
    ly = (lb[1] + lb[3]) / 2 if len(lb) == 4 else lb[1]
    candidates = []
    for block in page.get("blocks", []):
        if block.get("type") != "text" or block["id"] == label_block["id"]:
            continue
        bb = block["bbox"]
        bx = (bb[0] + bb[2]) / 2 if len(bb) == 4 else bb[0]
        by = (bb[1] + bb[3]) / 2 if len(bb) == 4 else bb[1]
        dist = ((bx - lx) ** 2 + (by - ly) ** 2) ** 0.5
        if dist < max_distance and (bx >= lx - 50 or by >= ly - 30):
            candidates.append({**block, "page_number": page_num, "distance": dist})
    candidates.sort(key=lambda c: c["distance"])
    return candidates[:3]


def evaluate_rules_on_block(
    block: dict[str, Any],
    page: dict[str, Any],
    rules: list[dict[str, Any]],
) -> dict[str, Any] | None:
    content = block.get("content", "")
    page_num = page["page_number"]
    page_w = page.get("width", 595)
    page_h = page.get("height", 842)
    center = _bbox_center(block.get("bbox", [0, 0, 0, 0]))

    sorted_rules = sorted(rules, key=lambda r: r.get("priority", 10))

    for rule in sorted_rules:
        if not rule.get("is_active", True):
            continue
        rule_type = rule.get("rule_type")

        if rule_type == "bbox" and rule.get("page") == page_num and rule.get("region"):
            if _point_in_region(center, rule["region"], page_w, page_h):
                return rule

        if rule_type == "regex" and rule.get("pattern"):
            try:
                if re.search(rule["pattern"], content, re.IGNORECASE):
                    return rule
            except re.error:
                continue

    return None


def build_ignored_block_ids(
    pages: list[dict[str, Any]], rules: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    ignored: dict[str, dict[str, Any]] = {}

    for rule in sorted(rules, key=lambda r: r.get("priority", 10)):
        if not rule.get("is_active", True):
            continue
        if rule.get("rule_type") == "label_proximity" and rule.get("label"):
            for label_block in _find_label_blocks(pages, rule["label"]):
                for value_block in _find_value_near_label(pages, label_block):
                    ignored[value_block["id"]] = rule

    for page in pages:
        for block in page.get("blocks", []):
            if block["id"] in ignored:
                continue
            matched = evaluate_rules_on_block(block, page, rules)
            if matched:
                ignored[block["id"]] = matched

    return ignored


def align_blocks(
    ref_pages: list[dict[str, Any]], inc_pages: list[dict[str, Any]]
) -> list[tuple[dict[str, Any], dict[str, Any] | None, int]]:
    pairs: list[tuple[dict[str, Any], dict[str, Any] | None, int]] = []
    for ref_page in ref_pages:
        page_num = ref_page["page_number"]
        inc_page = next((p for p in inc_pages if p["page_number"] == page_num), None)
        if not inc_page:
            for block in ref_page.get("blocks", []):
                if block.get("type") == "text":
                    pairs.append((block, None, page_num))
            continue

        inc_text_blocks = [b for b in inc_page.get("blocks", []) if b.get("type") == "text"]
        used_inc: set[str] = set()

        for ref_block in ref_page.get("blocks", []):
            if ref_block.get("type") != "text":
                continue
            ref_content = ref_block.get("content", "").strip().lower()
            best_match = None
            best_score = 0
            for inc_block in inc_text_blocks:
                if inc_block["id"] in used_inc:
                    continue
                inc_content = inc_block.get("content", "").strip().lower()
                if ref_content == inc_content:
                    best_match = inc_block
                    best_score = 100
                    break
                ref_words = set(ref_content.split())
                inc_words = set(inc_content.split())
                if ref_words and inc_words:
                    overlap = len(ref_words & inc_words) / max(len(ref_words), len(inc_words))
                    if overlap > best_score:
                        best_score = overlap
                        best_match = inc_block
            if best_match and best_score > 0.3:
                used_inc.add(best_match["id"])
                pairs.append((ref_block, best_match, page_num))
            else:
                pairs.append((ref_block, None, page_num))

    return pairs
