import uuid
from typing import Any, Callable

from app.models.schemas import DiffClassification, DiffSeverity
from app.services.azure.document_intelligence import normalize_field_key
from app.services.rules.engine import get_field_names, get_field_rules, mask_ruled_fields


def _field_rule_matches(rule_field: str, adi_key: str) -> bool:
    return normalize_field_key(rule_field) == normalize_field_key(adi_key)


def _is_field_ignored(field_key: str, rules: list[dict[str, Any]]) -> dict[str, Any] | None:
    for rule in get_field_rules(rules):
        if _field_rule_matches(rule["field"], field_key):
            return rule
    return None


def _bbox_overlap(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b or len(a) < 4 or len(b) < 4:
        return 0.0
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    area = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    return inter / area if area > 0 else 0.0


def _make_azure_diff(
    page: int,
    bbox: list[float] | None,
    ref_val: str | None,
    inc_val: str | None,
    *,
    severity: str,
    classification: str,
    description: str,
    field_key: str | None = None,
    confidence: float | None = None,
    matched_rule: dict[str, Any] | None = None,
) -> dict[str, Any]:
    diff: dict[str, Any] = {
        "difference_id": f"d-{uuid.uuid4().hex[:8]}",
        "layer": "text",
        "source": "azure",
        "severity": severity,
        "classification": classification,
        "page": page,
        "bbox": bbox,
        "reference_value": ref_val,
        "incoming_value": inc_val,
        "description": description,
    }
    if field_key:
        diff["field"] = field_key
    if confidence is not None:
        diff["confidence"] = confidence
    if matched_rule:
        diff["matched_rule"] = matched_rule
    return diff


def _compare_kvp_fields(
    ref_adi: dict[str, Any],
    inc_adi: dict[str, Any],
    rules: list[dict[str, Any]],
    normalize: Callable[[str], str],
    confidence_threshold: float,
) -> list[dict[str, Any]]:
    ref_by_key: dict[str, dict[str, Any]] = {}
    for field in ref_adi.get("fields", []):
        kn = field.get("key_normalized") or normalize_field_key(field.get("key", ""))
        if kn and kn not in ref_by_key:
            ref_by_key[kn] = field

    inc_by_key: dict[str, dict[str, Any]] = {}
    for field in inc_adi.get("fields", []):
        kn = field.get("key_normalized") or normalize_field_key(field.get("key", ""))
        if kn and kn not in inc_by_key:
            inc_by_key[kn] = field

    diffs: list[dict[str, Any]] = []
    all_keys = sorted(set(ref_by_key) | set(inc_by_key))

    for key in all_keys:
        ref_f = ref_by_key.get(key)
        inc_f = inc_by_key.get(key)
        display_key = (ref_f or inc_f or {}).get("key", key)
        page = (inc_f or ref_f or {}).get("page", 1)
        bbox = (inc_f or ref_f or {}).get("bbox")
        ref_val = ref_f.get("value") if ref_f else None
        inc_val = inc_f.get("value") if inc_f else None
        conf = (inc_f or ref_f or {}).get("confidence")

        if ref_val == inc_val:
            continue

        rule = _is_field_ignored(display_key, rules)
        if rule and ref_val is not None and inc_val is not None:
            diffs.append(
                _make_azure_diff(
                    page,
                    bbox,
                    ref_val,
                    inc_val,
                    severity=DiffSeverity.IGNORED.value,
                    classification=DiffClassification.EXPECTED_DYNAMIC.value,
                    description=f"Expected dynamic field change ({display_key})",
                    field_key=display_key,
                    confidence=conf,
                    matched_rule={"rule_type": "field", "field": rule["field"]},
                )
            )
            continue

        if ref_f is None or inc_f is None:
            diffs.append(
                _make_azure_diff(
                    page,
                    bbox,
                    ref_val,
                    inc_val,
                    severity=DiffSeverity.CRITICAL.value,
                    classification=DiffClassification.UNEXPECTED.value,
                    description=f"Field missing or added ({display_key})",
                    field_key=display_key,
                    confidence=conf,
                )
            )
            continue

        severity = DiffSeverity.CRITICAL.value
        classification = DiffClassification.UNEXPECTED.value
        description = f"Field value mismatch ({display_key})"
        if conf is not None and conf < confidence_threshold:
            severity = DiffSeverity.WARNING.value
            classification = DiffClassification.NEEDS_REVIEW.value
            description = f"Low-confidence field change ({display_key})"

        diffs.append(
            _make_azure_diff(
                page,
                bbox,
                ref_val,
                inc_val,
                severity=severity,
                classification=classification,
                description=description,
                field_key=display_key,
                confidence=conf,
            )
        )

    return diffs


def _compare_paragraphs(
    ref_adi: dict[str, Any],
    inc_adi: dict[str, Any],
    rules: list[dict[str, Any]],
    normalize: Callable[[str], str],
    kvp_diff_keys: set[str],
) -> list[dict[str, Any]]:
    """Compare paragraphs not already covered by KVP field diffs."""
    field_names = get_field_names(rules)
    diffs: list[dict[str, Any]] = []

    ref_paras = ref_adi.get("paragraphs", [])
    inc_paras = inc_adi.get("paragraphs", [])

    for idx, ref_p in enumerate(ref_paras):
        if idx >= len(inc_paras):
            break
        inc_p = inc_paras[idx]
        ref_content = ref_p.get("content", "")
        inc_content = inc_p.get("content", "")
        if ref_content == inc_content:
            continue

        if field_names:
            ref_masked = normalize(mask_ruled_fields(ref_content, field_names))
            inc_masked = normalize(mask_ruled_fields(inc_content, field_names))
            if ref_masked == inc_masked:
                continue

        page = inc_p.get("page", ref_p.get("page", 1))
        bbox = inc_p.get("bbox") or ref_p.get("bbox")

        overlap_with_kvp = False
        for field in ref_adi.get("fields", []) + inc_adi.get("fields", []):
            kn = field.get("key_normalized", "")
            if kn in kvp_diff_keys and _bbox_overlap(bbox, field.get("bbox")) > 0.3:
                overlap_with_kvp = True
                break
        if overlap_with_kvp:
            continue

        diffs.append(
            _make_azure_diff(
                page,
                bbox,
                ref_content,
                inc_content,
                severity=DiffSeverity.CRITICAL.value,
                classification=DiffClassification.UNEXPECTED.value,
                description="Paragraph text mismatch (Azure layout)",
            )
        )

    return diffs


def compare_adi_documents(
    ref_adi: dict[str, Any],
    inc_adi: dict[str, Any],
    rules: list[dict[str, Any]],
    normalize: Callable[[str], str],
    confidence_threshold: float = 0.75,
) -> list[dict[str, Any]]:
    kvp_diffs = _compare_kvp_fields(ref_adi, inc_adi, rules, normalize, confidence_threshold)
    changed_keys = {
        normalize_field_key(d.get("field", ""))
        for d in kvp_diffs
        if d.get("field")
    }
    para_diffs = _compare_paragraphs(ref_adi, inc_adi, rules, normalize, changed_keys)
    return kvp_diffs + para_diffs
