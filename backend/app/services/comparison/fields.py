import uuid
from typing import Any, Callable

from app.models.schemas import DiffClassification, DiffSeverity
from app.services.comparison.tables import _is_key_value_table
from app.services.rules.engine import (
    discover_field_labels,
    get_field_rules,
    get_required_field_rules,
    value_matches_pattern,
    _scan_field_in_document,
)


def _make_field_diff(
    *,
    page: int,
    bbox: list[float] | None,
    ref_val: str | None,
    inc_val: str | None,
    severity: str,
    classification: str,
    description: str,
    matched_rule: dict[str, Any] | None = None,
) -> dict[str, Any]:
    diff: dict[str, Any] = {
        "difference_id": f"d-{uuid.uuid4().hex[:8]}",
        "layer": "field",
        "severity": severity,
        "classification": classification,
        "page": page,
        "bbox": bbox,
        "reference_value": ref_val,
        "incoming_value": inc_val,
        "description": description,
    }
    if matched_rule:
        diff["matched_rule"] = matched_rule
    return diff


def collect_field_names(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    rules: list[dict[str, Any]],
) -> list[str]:
    names: dict[str, str] = {}
    for rule in get_field_rules(rules):
        field = rule.get("field", "").strip()
        if field:
            names[field.lower()] = field

    for parsed in (ref_parsed, inc_parsed):
        for page in parsed.get("pages", []):
            for block in page.get("blocks", []):
                content = block.get("content", "")
                for label in discover_field_labels(content):
                    names[label.lower()] = label
        for table in parsed.get("tables") or []:
            if not _is_key_value_table(table):
                continue
            for row in table.get("rows") or []:
                cells = row.get("cells") or []
                if not cells:
                    continue
                label = cells[0].strip().rstrip(":")
                if label:
                    names[label.lower()] = label

    return sorted(names.values(), key=str.lower)


def _rule_for_field(rules: list[dict[str, Any]], field: str) -> dict[str, Any] | None:
    key = field.lower()
    for rule in get_field_rules(rules):
        if rule.get("field", "").lower() == key:
            return rule
    return None


def compare_fields_layer(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    rules: list[dict[str, Any]],
    normalize: Callable[[str], str],
) -> list[dict[str, Any]]:
    diffs: list[dict[str, Any]] = []
    required_fields = {r["field"].lower() for r in get_required_field_rules(rules)}

    for field in collect_field_names(ref_parsed, inc_parsed, rules):
        rule = _rule_for_field(rules, field)
        scan_rule = rule or {"field": field, "rule_type": "field"}
        ref = _scan_field_in_document(ref_parsed, scan_rule)
        inc = _scan_field_in_document(inc_parsed, scan_rule)

        ref_val = (ref.get("value") or "").strip() if ref.get("ok") else (ref.get("value") or "").strip()
        inc_val = (inc.get("value") or "").strip() if inc.get("ok") else (inc.get("value") or "").strip()
        page = inc.get("page") or ref.get("page") or 1
        bbox = inc.get("bbox") or ref.get("bbox")

        if normalize(ref_val) == normalize(inc_val):
            continue

        ignore_dynamic = rule.get("ignore_dynamic", True) if rule else False
        pattern = rule.get("pattern") if rule else None
        required = rule.get("required", False) if rule else field.lower() in required_fields

        if required and not inc.get("ok"):
            if inc.get("reason") == "missing":
                diffs.append(
                    _make_field_diff(
                        page=page,
                        bbox=bbox,
                        ref_val=ref_val or None,
                        inc_val=None,
                        severity=DiffSeverity.CRITICAL.value,
                        classification=DiffClassification.MISSING_REQUIRED.value,
                        description=f"Required field missing ({field})",
                        matched_rule={"rule_type": "field", "field": field, "required": True},
                    )
                )
            else:
                diffs.append(
                    _make_field_diff(
                        page=page,
                        bbox=bbox,
                        ref_val=ref_val or None,
                        inc_val=inc_val or "",
                        severity=DiffSeverity.CRITICAL.value,
                        classification=DiffClassification.MISSING_REQUIRED.value,
                        description=f"Required field empty ({field})",
                        matched_rule={"rule_type": "field", "field": field, "required": True},
                    )
                )
            continue

        if rule and ignore_dynamic:
            diffs.append(
                _make_field_diff(
                    page=page,
                    bbox=bbox,
                    ref_val=ref_val or None,
                    inc_val=inc_val or None,
                    severity=DiffSeverity.IGNORED.value,
                    classification=DiffClassification.EXPECTED_DYNAMIC.value,
                    description=f"Expected dynamic field change ({field})",
                    matched_rule={"rule_type": "field", "field": field},
                )
            )
            continue

        if pattern and inc_val and not value_matches_pattern(inc_val, pattern):
            diffs.append(
                _make_field_diff(
                    page=page,
                    bbox=bbox,
                    ref_val=ref_val or None,
                    inc_val=inc_val,
                    severity=DiffSeverity.CRITICAL.value,
                    classification=DiffClassification.PATTERN_MISMATCH.value,
                    description=f"Field value does not match pattern ({field})",
                    matched_rule={"rule_type": "field", "field": field, "pattern": pattern},
                )
            )
            continue

        diffs.append(
            _make_field_diff(
                page=page,
                bbox=bbox,
                ref_val=ref_val or None,
                inc_val=inc_val or None,
                severity=DiffSeverity.CRITICAL.value,
                classification=DiffClassification.UNEXPECTED.value,
                description=f"Field value changed ({field})",
            )
        )

    return diffs


def field_names_with_values(parsed: dict[str, Any], field_names: list[str]) -> set[str]:
    covered: set[str] = set()
    for field in field_names:
        scan = _scan_field_in_document(parsed, {"field": field})
        if scan.get("ok") or scan.get("reason") == "empty":
            covered.add(field.lower())
    return covered


def block_contains_field(content: str, field_names: list[str]) -> bool:
    lower = content.lower()
    for field in field_names:
        label = field.strip().rstrip(":").lower()
        if f"{label}:" in lower or f"{label}  " in lower or lower.startswith(label):
            return True
    return False
