import uuid
from typing import Any, Callable

from app.models.schemas import DiffClassification, DiffSeverity
from app.services.comparison.azure_fields import compare_adi_documents
from app.services.comparison.engine import compare_local_text_and_layout, compare_visual
from app.services.comparison.engine import _normalize_text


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


def _same_page(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return (a.get("page") or 1) == (b.get("page") or 1)


def _overlaps(diff_a: dict[str, Any], diff_b: dict[str, Any], threshold: float = 0.12) -> bool:
    if not _same_page(diff_a, diff_b):
        return False
    return _bbox_overlap(diff_a.get("bbox"), diff_b.get("bbox")) >= threshold


def _is_significant_local(diff: dict[str, Any]) -> bool:
    return diff.get("severity") in (DiffSeverity.CRITICAL.value, DiffSeverity.WARNING.value)


def _is_significant_azure(diff: dict[str, Any]) -> bool:
    return diff.get("classification") != DiffClassification.EXPECTED_DYNAMIC.value and diff.get(
        "severity"
    ) != DiffSeverity.IGNORED.value


def detect_cross_check_conflicts(
    azure_diffs: list[dict[str, Any]],
    local_diffs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    significant_azure = [d for d in azure_diffs if _is_significant_azure(d)]
    significant_local = [d for d in local_diffs if _is_significant_local(d)]

    for local in significant_local:
        matched = any(_overlaps(local, azure) for azure in significant_azure)
        if not matched:
            conflicts.append(
                {
                    "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                    "layer": "text",
                    "source": "cross_check",
                    "severity": DiffSeverity.WARNING.value,
                    "classification": DiffClassification.NEEDS_REVIEW.value,
                    "page": local.get("page", 1),
                    "bbox": local.get("bbox"),
                    "reference_value": local.get("reference_value"),
                    "incoming_value": local.get("incoming_value"),
                    "description": "Local parser detected a change not reported by Azure fields",
                }
            )

    for azure in significant_azure:
        if azure.get("classification") == DiffClassification.NEEDS_REVIEW.value:
            continue
        matched = any(_overlaps(azure, local) for local in significant_local)
        if not matched:
            conflicts.append(
                {
                    "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                    "layer": "text",
                    "source": "cross_check",
                    "severity": DiffSeverity.WARNING.value,
                    "classification": DiffClassification.NEEDS_REVIEW.value,
                    "page": azure.get("page", 1),
                    "bbox": azure.get("bbox"),
                    "reference_value": azure.get("reference_value"),
                    "incoming_value": azure.get("incoming_value"),
                    "field": azure.get("field"),
                    "description": "Azure reported a field change not confirmed by local parser",
                }
            )

    return conflicts


def _build_summary(differences: list[dict[str, Any]]) -> dict[str, Any]:
    critical = sum(1 for d in differences if d["severity"] == DiffSeverity.CRITICAL.value)
    warning = sum(1 for d in differences if d["severity"] == DiffSeverity.WARNING.value)
    ignored = sum(1 for d in differences if d["severity"] == DiffSeverity.IGNORED.value)
    review = sum(
        1 for d in differences if d.get("classification") == DiffClassification.NEEDS_REVIEW.value
    )
    passed = critical == 0
    return {
        "passed": passed,
        "total_differences": len(differences),
        "critical": critical,
        "warning": warning,
        "ignored": ignored,
        "needs_review": review,
        "info": sum(1 for d in differences if d["severity"] == DiffSeverity.INFO.value),
        "pipeline": "hybrid",
    }


def compare_hybrid(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    ref_adi: dict[str, Any],
    inc_adi: dict[str, Any],
    rules: list[dict[str, Any]],
    config: dict[str, Any],
    ref_bytes: bytes,
    inc_bytes: bytes,
) -> dict[str, Any]:
    ignore_case = config.get("ignore_case", False)
    ignore_whitespace = config.get("ignore_whitespace", False)
    layers = config.get("layers", ["text", "layout", "visual", "structural"])
    confidence_threshold = float(config.get("azure_confidence_threshold", 0.75))

    normalize: Callable[[str], str] = lambda t: _normalize_text(t, ignore_case, ignore_whitespace)
    differences: list[dict[str, Any]] = []

    if "structural" in layers:
        ref_pages = ref_parsed.get("page_count") or ref_adi.get("page_count", 0)
        inc_pages = inc_parsed.get("page_count") or inc_adi.get("page_count", 0)
        if ref_pages != inc_pages:
            differences.append(
                {
                    "difference_id": f"d-{uuid.uuid4().hex[:8]}",
                    "layer": "structural",
                    "severity": DiffSeverity.CRITICAL.value,
                    "classification": DiffClassification.UNEXPECTED.value,
                    "page": 0,
                    "bbox": None,
                    "reference_value": str(ref_pages),
                    "incoming_value": str(inc_pages),
                    "description": "Page count mismatch",
                }
            )

    azure_diffs: list[dict[str, Any]] = []
    local_diffs: list[dict[str, Any]] = []

    if "text" in layers:
        azure_diffs = compare_adi_documents(ref_adi, inc_adi, rules, normalize, confidence_threshold)
        local_diffs = compare_local_text_and_layout(
            ref_parsed, inc_parsed, rules, config, layers=["text", "layout"]
        )
        differences.extend(azure_diffs)
        differences.extend(detect_cross_check_conflicts(azure_diffs, local_diffs))

    if "visual" in layers:
        differences.extend(compare_visual(ref_parsed, inc_parsed, ref_bytes, inc_bytes, config))

    summary = _build_summary(differences)
    return {
        "differences": differences,
        "summary": summary,
        "scores": {
            "similarity": max(0, 100 - summary["critical"] * 10 - summary["warning"] * 3),
            "confidence": 0.92 if summary["passed"] else max(0.5, 1 - summary["critical"] * 0.05),
        },
    }
