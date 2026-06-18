import re
import uuid
from typing import Any, Callable

from app.models.schemas import DiffClassification, DiffSeverity

MASK = "{{}}"
NEXT_LABEL_RE = re.compile(r"\s{2,}[A-Za-z][A-Za-z0-9 #]*\s*:")


def normalize_rule(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize stored rules to the field rule shape (supports legacy entries)."""
    rule_type = raw.get("rule_type", "field")
    if rule_type == "field":
        field = raw.get("field") or raw.get("label")
    elif rule_type == "label_proximity":
        field = raw.get("label")
    elif rule_type == "regex":
        pattern = (raw.get("pattern") or "").strip().lstrip("^").rstrip(".*$").rstrip(":").strip()
        field = pattern or raw.get("label")
    else:
        field = raw.get("field") or raw.get("label")

    if not field:
        return raw

    return {
        "rule_type": "field",
        "field": str(field).strip().rstrip(":"),
        "priority": raw.get("priority", 10),
        "is_active": raw.get("is_active", True),
    }


def get_field_names(rules: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for rule in sorted((normalize_rule(r) for r in rules), key=lambda r: r.get("priority", 10)):
        if not rule.get("is_active", True) or rule.get("rule_type") != "field":
            continue
        field = rule.get("field", "").strip()
        key = field.lower()
        if field and key not in seen:
            seen.add(key)
            names.append(field)
    return names


def _find_label_pos(text: str, label: str) -> int:
    label_clean = label.strip().rstrip(":").lower()
    lower = text.lower()
    for variant in (label_clean + ":", label_clean):
        pos = lower.find(variant)
        if pos >= 0:
            return pos
    return -1


def _value_end(text: str, value_start: int, boundary_labels: list[str]) -> int:
    end = len(text)
    for other in boundary_labels:
        pos = _find_label_pos(text[value_start:], other)
        if pos >= 0:
            end = min(end, value_start + pos)
    match = NEXT_LABEL_RE.search(text, value_start)
    if match:
        end = min(end, match.start())
    return end


def extract_field_value(text: str, field: str, boundary_labels: list[str]) -> str | None:
    pos = _find_label_pos(text, field)
    if pos < 0:
        return None
    label = field.strip().rstrip(":")
    start = pos + len(label)
    while start < len(text) and text[start] in ": \t":
        start += 1
    end = _value_end(text, start, boundary_labels)
    return text[start:end].strip()


def mask_ruled_fields(text: str, ruled_fields: list[str], boundary_labels: list[str]) -> str:
    if not ruled_fields:
        return text

    spans: list[tuple[int, int]] = []
    for field in ruled_fields:
        pos = _find_label_pos(text, field)
        if pos < 0:
            continue
        label = field.strip().rstrip(":")
        value_start = pos + len(label)
        while value_start < len(text) and text[value_start] in ": \t":
            value_start += 1
        value_end = _value_end(text, value_start, boundary_labels)
        if value_end > value_start:
            spans.append((value_start, value_end))

    if not spans:
        return text

    spans.sort()
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    result = text
    for start, end in reversed(merged):
        result = result[:start] + MASK + result[end:]
    return result


def compare_block_text(
    ref_block: dict[str, Any],
    inc_block: dict[str, Any],
    page_num: int,
    rules: list[dict[str, Any]],
    normalize: Callable[[str], str],
) -> list[dict[str, Any]]:
    ref_content = ref_block.get("content", "")
    inc_content = inc_block.get("content", "")
    if ref_content == inc_content:
        return []

    field_names = get_field_names(rules)
    if not field_names:
        return [
            {
                "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                "layer": "text",
                "severity": DiffSeverity.CRITICAL.value,
                "classification": DiffClassification.UNEXPECTED.value,
                "page": page_num,
                "bbox": inc_block.get("bbox"),
                "reference_value": ref_content,
                "incoming_value": inc_content,
                "description": "Unexpected text change",
            }
        ]

    boundaries = field_names
    ref_masked = normalize(mask_ruled_fields(ref_content, field_names, boundaries))
    inc_masked = normalize(mask_ruled_fields(inc_content, field_names, boundaries))

    if ref_masked != inc_masked:
        return [
            {
                "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                "layer": "text",
                "severity": DiffSeverity.CRITICAL.value,
                "classification": DiffClassification.UNEXPECTED.value,
                "page": page_num,
                "bbox": inc_block.get("bbox"),
                "reference_value": ref_content,
                "incoming_value": inc_content,
                "description": "Unexpected text change",
            }
        ]

    diffs: list[dict[str, Any]] = []
    for field in field_names:
        ref_val = extract_field_value(ref_content, field, boundaries)
        inc_val = extract_field_value(inc_content, field, boundaries)
        if ref_val is None and inc_val is None:
            continue
        if ref_val != inc_val:
            diffs.append(
                {
                    "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                    "layer": "text",
                    "severity": DiffSeverity.IGNORED.value,
                    "classification": DiffClassification.EXPECTED_DYNAMIC.value,
                    "page": page_num,
                    "bbox": inc_block.get("bbox"),
                    "reference_value": ref_content,
                    "incoming_value": inc_content,
                    "matched_rule": {"rule_type": "field", "field": field},
                    "description": f"Expected dynamic field change ({field})",
                }
            )
            break

    return diffs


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
