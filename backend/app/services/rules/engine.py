import re
import uuid
from typing import Any, Callable

from app.models.schemas import DiffClassification, DiffSeverity

MASK = "{{}}"

def _colon_label_starts(text: str) -> list[int]:
    """Walk colon positions and extract the field label immediately before each."""
    starts: list[int] = []
    for match in re.finditer(r"\s*:", text):
        colon = match.start()
        before = text[:colon].rstrip()
        if not before:
            continue
        words = before.split()
        for size in (3, 2, 1):
            if len(words) < size:
                continue
            candidate = " ".join(words[-size:])
            if size == 3 and words[-2].lower() != "of":
                continue
            if not _looks_like_field_label(candidate):
                continue
            start = before.rfind(candidate)
            if start >= 0:
                starts.append(start)
                break
    return starts


def normalize_rule(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize stored rules to field or zone rule shape (supports legacy entries)."""
    rule_type = raw.get("rule_type", "field")

    if rule_type == "zone":
        field = raw.get("field") or raw.get("label") or "zone"
        bbox = raw.get("bbox")
        if bbox and len(bbox) == 4:
            bbox = [float(v) for v in bbox]
        else:
            bbox = None
        page = raw.get("page")
        return {
            "rule_type": "zone",
            "field": str(field).strip().rstrip(":"),
            "page": int(page) if page is not None else None,
            "bbox": bbox,
            "priority": raw.get("priority", 10),
            "is_active": raw.get("is_active", True),
        }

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

    bbox = raw.get("bbox")
    if bbox and len(bbox) == 4:
        bbox = [float(v) for v in bbox]
    else:
        bbox = None
    page = raw.get("page")

    return {
        "rule_type": "field",
        "field": str(field).strip().rstrip(":"),
        "page": int(page) if page is not None else None,
        "bbox": bbox,
        "priority": raw.get("priority", 10),
        "is_active": raw.get("is_active", True),
    }


def get_active_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        normalize_rule(r)
        for r in sorted(rules, key=lambda r: r.get("priority", 10))
        if r.get("is_active", True)
    ]


def get_field_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for rule in get_active_rules(rules):
        if rule.get("rule_type") != "field":
            continue
        field = rule.get("field", "").strip()
        key = field.lower()
        if field and key not in seen:
            seen.add(key)
            result.append(rule)
    return result


def get_field_names(rules: list[dict[str, Any]]) -> list[str]:
    return [r["field"] for r in get_field_rules(rules)]


def get_zone_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in get_active_rules(rules) if r.get("rule_type") == "zone" and r.get("bbox")]


def _find_label_pos(text: str, label: str) -> int:
    label_clean = label.strip().rstrip(":").lower()
    lower = text.lower()
    for variant in (label_clean + ":", label_clean):
        pos = lower.find(variant)
        if pos >= 0:
            return pos
    return -1


def _looks_like_label(text: str) -> bool:
    t = text.strip()
    if not t or not t[0].isalpha():
        return False
    if re.fullmatch(r"[\d$.,\-/]+", t):
        return False
    if "$" in t and sum(c.isdigit() for c in t) > len(t) * 0.3:
        return False
    return True


def _looks_like_field_label(label: str) -> bool:
    """Heuristic for colon-style field labels (not inline values)."""
    words = label.split()
    if not words:
        return False
    if len(words) == 3 and words[1].lower() == "of":
        return words[0][0].isupper() and words[2][0].isupper()
    if len(words) > 2:
        return False
    if re.search(r"\d", label) and "#" not in label:
        return False
    return all(w[0].isupper() or w == "#" for w in words)


def discover_label_starts(text: str) -> list[int]:
    """Find start indices of field labels (colon style or gap-separated)."""
    starts: set[int] = set(_colon_label_starts(text))

    parts = re.split(r"\s{2,}", text)
    offset = 0
    for i, part in enumerate(parts):
        part = part.strip()
        if not part:
            continue
        part_start = text.find(part, offset)
        if part_start < 0:
            continue
        if _looks_like_label(part) and i + 1 < len(parts):
            starts.add(part_start)
        offset = part_start + len(part)

    return sorted(starts)


def discover_field_labels(text: str) -> list[str]:
    """Return deduplicated field label strings found in a text block."""
    labels: list[str] = []
    seen: set[str] = set()

    for pos in _colon_label_starts(text):
        colon = text.find(":", pos)
        if colon < 0:
            continue
        label = text[pos:colon].strip().rstrip(":")
        key = label.lower()
        if label and key not in seen:
            seen.add(key)
            labels.append(label)

    parts = re.split(r"\s{2,}", text)
    for i, part in enumerate(parts):
        part = part.strip()
        if not part:
            continue
        if _looks_like_label(part) and i + 1 < len(parts):
            key = part.lower()
            if key not in seen:
                seen.add(key)
                labels.append(part)

    return labels


def _value_end(text: str, value_start: int, label_starts: list[int], current_label_start: int) -> int:
    end = len(text)
    for pos in label_starts:
        if pos > value_start and pos != current_label_start:
            end = min(end, pos)
    return end


def extract_field_value(text: str, field: str, label_starts: list[int] | None = None) -> str | None:
    pos = _find_label_pos(text, field)
    if pos < 0:
        return None
    label = field.strip().rstrip(":")
    start = pos + len(label)
    while start < len(text) and text[start] in ": \t":
        start += 1
    if label_starts is None:
        label_starts = discover_label_starts(text)
    end = _value_end(text, start, label_starts, pos)
    return text[start:end].strip()


def mask_ruled_fields(text: str, ruled_fields: list[str], label_starts: list[int] | None = None) -> str:
    if not ruled_fields:
        return text

    if label_starts is None:
        label_starts = discover_label_starts(text)

    spans: list[tuple[int, int]] = []
    for field in ruled_fields:
        pos = _find_label_pos(text, field)
        if pos < 0:
            continue
        label = field.strip().rstrip(":")
        value_start = pos + len(label)
        while value_start < len(text) and text[value_start] in ": \t":
            value_start += 1
        value_end = _value_end(text, value_start, label_starts, pos)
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


def _bbox_intersection_ratio(block_bbox: list[float], zone_bbox: list[float]) -> float:
    if len(block_bbox) < 4 or len(zone_bbox) < 4:
        return 0.0
    x0 = max(block_bbox[0], zone_bbox[0])
    y0 = max(block_bbox[1], zone_bbox[1])
    x1 = min(block_bbox[2], zone_bbox[2])
    y1 = min(block_bbox[3], zone_bbox[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    block_area = max(0.0, block_bbox[2] - block_bbox[0]) * max(0.0, block_bbox[3] - block_bbox[1])
    if block_area <= 0:
        return 0.0
    return inter / block_area


def _rule_matches_block(rule: dict[str, Any], block: dict[str, Any], page_num: int, min_overlap: float = 0.25) -> bool:
    rule_page = rule.get("page")
    if rule_page is not None and rule_page != page_num:
        return False
    bbox = rule.get("bbox")
    if not bbox:
        return True
    block_bbox = block.get("bbox")
    if not block_bbox:
        return False
    return _bbox_intersection_ratio(block_bbox, bbox) >= min_overlap


def _make_text_diff(
    page_num: int,
    bbox: list[float] | None,
    ref_val: str | None,
    inc_val: str | None,
    *,
    severity: str,
    classification: str,
    description: str,
    matched_rule: dict[str, Any] | None = None,
) -> dict[str, Any]:
    diff: dict[str, Any] = {
        "difference_id": f"d-{uuid.uuid4().hex[:8]}",
        "layer": "text",
        "severity": severity,
        "classification": classification,
        "page": page_num,
        "bbox": bbox,
        "reference_value": ref_val,
        "incoming_value": inc_val,
        "description": description,
    }
    if matched_rule:
        diff["matched_rule"] = matched_rule
    return diff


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

    bbox = inc_block.get("bbox")

    for zone in get_zone_rules(rules):
        if not _rule_matches_block(zone, inc_block, page_num):
            continue
        return [
            _make_text_diff(
                page_num,
                bbox,
                ref_content,
                inc_content,
                severity=DiffSeverity.IGNORED.value,
                classification=DiffClassification.EXPECTED_DYNAMIC.value,
                description=f"Expected dynamic change in zone ({zone['field']})",
                matched_rule={"rule_type": "zone", "field": zone["field"]},
            )
        ]

    field_rules = get_field_rules(rules)
    if not field_rules:
        return [
            _make_text_diff(
                page_num,
                bbox,
                ref_content,
                inc_content,
                severity=DiffSeverity.CRITICAL.value,
                classification=DiffClassification.UNEXPECTED.value,
                description="Unexpected text change",
            )
        ]

    applicable_fields: list[str] = []
    for rule in field_rules:
        field = rule["field"]
        if not _rule_matches_block(rule, inc_block, page_num):
            continue
        if rule.get("bbox") or _find_label_pos(ref_content, field) >= 0 or _find_label_pos(inc_content, field) >= 0:
            applicable_fields.append(field)

    if not applicable_fields:
        return [
            _make_text_diff(
                page_num,
                bbox,
                ref_content,
                inc_content,
                severity=DiffSeverity.CRITICAL.value,
                classification=DiffClassification.UNEXPECTED.value,
                description="Unexpected text change",
            )
        ]

    ref_labels = discover_label_starts(ref_content)
    inc_labels = discover_label_starts(inc_content)
    ref_masked = normalize(mask_ruled_fields(ref_content, applicable_fields, ref_labels))
    inc_masked = normalize(mask_ruled_fields(inc_content, applicable_fields, inc_labels))

    if ref_masked != inc_masked:
        return [
            _make_text_diff(
                page_num,
                bbox,
                ref_content,
                inc_content,
                severity=DiffSeverity.CRITICAL.value,
                classification=DiffClassification.UNEXPECTED.value,
                description="Unexpected text change",
            )
        ]

    diffs: list[dict[str, Any]] = []
    for field in applicable_fields:
        ref_val = extract_field_value(ref_content, field, ref_labels)
        inc_val = extract_field_value(inc_content, field, inc_labels)
        if ref_val is None and inc_val is None:
            continue
        if ref_val != inc_val:
            diffs.append(
                _make_text_diff(
                    page_num,
                    bbox,
                    ref_val,
                    inc_val,
                    severity=DiffSeverity.IGNORED.value,
                    classification=DiffClassification.EXPECTED_DYNAMIC.value,
                    description=f"Expected dynamic field change ({field})",
                    matched_rule={"rule_type": "field", "field": field},
                )
            )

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
