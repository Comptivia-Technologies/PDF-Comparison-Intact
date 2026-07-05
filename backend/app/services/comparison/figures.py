import uuid
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.models.schemas import DiffClassification, DiffSeverity
from app.services.parsing.figure_crops import compare_figure_crop_similarity
from app.services.rules.engine import get_zone_rules, _rule_matches_block


def _bbox_area(bbox: list[float]) -> float:
    if len(bbox) < 4:
        return 0.0
    return max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1])


def _bbox_center(bbox: list[float]) -> tuple[float, float]:
    if len(bbox) < 4:
        return (0.0, 0.0)
    return ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)


def _bbox_intersection(a: list[float], b: list[float]) -> float:
    if len(a) < 4 or len(b) < 4:
        return 0.0
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def _bbox_iou(a: list[float], b: list[float]) -> float:
    inter = _bbox_intersection(a, b)
    if inter <= 0:
        return 0.0
    union = _bbox_area(a) + _bbox_area(b) - inter
    return inter / union if union > 0 else 0.0


def _center_distance(a: list[float], b: list[float]) -> float:
    ax, ay = _bbox_center(a)
    bx, by = _bbox_center(b)
    return ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5


def _match_score(ref_figure: dict[str, Any], inc_figure: dict[str, Any]) -> float:
    ref_bbox = ref_figure.get("bbox") or []
    inc_bbox = inc_figure.get("bbox") or []
    if len(ref_bbox) < 4 or len(inc_bbox) < 4:
        return 0.0
    iou = _bbox_iou(ref_bbox, inc_bbox)
    dist = _center_distance(ref_bbox, inc_bbox)
    proximity = max(0.0, 1.0 - dist / 2.5)
    return iou * 70.0 + proximity * 30.0


def _figure_label(figure: dict[str, Any], index: int) -> str:
    caption = (figure.get("caption") or "").strip()
    if caption:
        return caption[:80]
    figure_id = figure.get("id")
    if figure_id:
        return f"Figure {figure_id}"
    return f"Figure #{index + 1}"


def _figure_in_ignored_zone(figure: dict[str, Any], rules: list[dict[str, Any]]) -> bool:
    page_num = figure.get("page_number") or 1
    block = {"bbox": figure.get("bbox") or []}
    for zone in get_zone_rules(rules):
        if _rule_matches_block(zone, block, page_num):
            return True
    return False


def _make_visual_diff(
    *,
    page: int,
    bbox: list[float] | None,
    ref_val: str | None,
    inc_val: str | None,
    description: str,
    severity: str = DiffSeverity.CRITICAL.value,
    similarity_score: float | None = None,
) -> dict[str, Any]:
    diff: dict[str, Any] = {
        "difference_id": f"d-{uuid.uuid4().hex[:8]}",
        "layer": "visual",
        "severity": severity,
        "classification": DiffClassification.UNEXPECTED.value,
        "page": page,
        "bbox": bbox,
        "reference_value": ref_val,
        "incoming_value": inc_val,
        "description": description,
    }
    if similarity_score is not None:
        diff["similarity_score"] = round(similarity_score, 4)
    return diff


def compare_figures_layer(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    rules: list[dict[str, Any]],
    tolerance_pct: float,
    *,
    ref_assets_dir: Path | str | None = None,
    inc_assets_dir: Path | str | None = None,
) -> list[dict[str, Any]]:
    ref_figures = ref_parsed.get("figures") or []
    inc_figures = inc_parsed.get("figures") or []
    if not ref_figures and not inc_figures:
        return []

    position_threshold = max(0.15, tolerance_pct * 5)
    diffs: list[dict[str, Any]] = []

    ref_by_page: dict[int, list[dict[str, Any]]] = {}
    inc_by_page: dict[int, list[dict[str, Any]]] = {}
    for fig in ref_figures:
        ref_by_page.setdefault(fig.get("page_number") or 1, []).append(fig)
    for fig in inc_figures:
        inc_by_page.setdefault(fig.get("page_number") or 1, []).append(fig)

    all_pages = sorted(set(ref_by_page) | set(inc_by_page))
    for page_num in all_pages:
        ref_page = ref_by_page.get(page_num, [])
        inc_page = inc_by_page.get(page_num, [])
        used_inc: set[str] = set()

        for ref_idx, ref_figure in enumerate(ref_page):
            if _figure_in_ignored_zone(ref_figure, rules):
                continue
            ref_id = ref_figure.get("id") or f"ref-{ref_idx}"
            label = _figure_label(ref_figure, ref_idx)
            best_match = None
            best_score = 0.0
            for inc_figure in inc_page:
                inc_id = inc_figure.get("id") or id(inc_figure)
                if inc_id in used_inc:
                    continue
                if _figure_in_ignored_zone(inc_figure, rules):
                    continue
                score = _match_score(ref_figure, inc_figure)
                if score > best_score:
                    best_score = score
                    best_match = inc_figure

            if best_match is None or best_score < 25.0:
                diffs.append(
                    _make_visual_diff(
                        page=page_num,
                        bbox=ref_figure.get("bbox"),
                        ref_val=label,
                        inc_val=None,
                        description=f"Image or figure missing ({label})",
                    )
                )
                continue

            used_inc.add(best_match.get("id") or id(best_match))
            ref_bbox = ref_figure.get("bbox") or []
            inc_bbox = best_match.get("bbox") or []
            if len(ref_bbox) >= 4 and len(inc_bbox) >= 4:
                dx = abs(_bbox_center(ref_bbox)[0] - _bbox_center(inc_bbox)[0])
                dy = abs(_bbox_center(ref_bbox)[1] - _bbox_center(inc_bbox)[1])
                if dx > position_threshold or dy > position_threshold:
                    diffs.append(
                        _make_visual_diff(
                            page=page_num,
                            bbox=inc_bbox,
                            ref_val=label,
                            inc_val=_figure_label(best_match, 0),
                            description=f"Image or figure moved ({label})",
                            severity=DiffSeverity.WARNING.value,
                        )
                    )

            ref_caption = (ref_figure.get("caption") or "").strip()
            inc_caption = (best_match.get("caption") or "").strip()
            if ref_caption and inc_caption and ref_caption != inc_caption:
                diffs.append(
                    _make_visual_diff(
                        page=page_num,
                        bbox=inc_bbox,
                        ref_val=ref_caption,
                        inc_val=inc_caption,
                        description=f"Figure caption changed ({label})",
                        severity=DiffSeverity.WARNING.value,
                    )
                )

            similarity = compare_figure_crop_similarity(
                ref_assets_dir, inc_assets_dir, ref_figure, best_match
            )
            if similarity is not None and similarity < settings.visual_similarity_threshold:
                pct = similarity * 100
                threshold_pct = settings.visual_similarity_threshold * 100
                diffs.append(
                    _make_visual_diff(
                        page=page_num,
                        bbox=inc_bbox,
                        ref_val=label,
                        inc_val=_figure_label(best_match, 0),
                        description=(
                            f"Image content changed ({label}, "
                            f"similarity {pct:.1f}% < {threshold_pct:.0f}%)"
                        ),
                        similarity_score=similarity,
                    )
                )

        for inc_idx, inc_figure in enumerate(inc_page):
            inc_id = inc_figure.get("id") or id(inc_figure)
            if inc_id in used_inc:
                continue
            if _figure_in_ignored_zone(inc_figure, rules):
                continue
            label = _figure_label(inc_figure, inc_idx)
            diffs.append(
                _make_visual_diff(
                    page=page_num,
                    bbox=inc_figure.get("bbox"),
                    ref_val=None,
                    inc_val=label,
                    description=f"Image or figure added ({label})",
                )
            )

    return diffs
