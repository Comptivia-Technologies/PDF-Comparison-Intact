import uuid
from typing import Any, Callable

from app.models.schemas import DiffClassification, DiffSeverity


def _normalize_row_key(cells: list[str], normalize: Callable[[str], str]) -> str:
    for cell in cells:
        text = normalize(cell)
        if text and not _looks_like_header_cell(text):
            return text
    return normalize(cells[0]) if cells else ""


def _looks_like_header_cell(text: str) -> bool:
    headers = {
        "description",
        "coverage period",
        "premium",
        "amount",
        "qty",
        "quantity",
        "unit price",
        "total",
    }
    return text in headers


def _is_header_row(cells: list[str], normalize: Callable[[str], str]) -> bool:
    non_empty = [normalize(c) for c in cells if c.strip()]
    if not non_empty:
        return True
    header_like = sum(1 for c in non_empty if _looks_like_header_cell(c))
    return header_like >= max(1, len(non_empty) // 2)


def _make_table_diff(
    *,
    page: int,
    bbox: list[float] | None,
    ref_val: str | None,
    inc_val: str | None,
    description: str,
    severity: str = DiffSeverity.CRITICAL.value,
    classification: str = DiffClassification.UNEXPECTED.value,
) -> dict[str, Any]:
    return {
        "difference_id": f"d-{uuid.uuid4().hex[:8]}",
        "layer": "table",
        "severity": severity,
        "classification": classification,
        "page": page,
        "bbox": bbox,
        "reference_value": ref_val,
        "incoming_value": inc_val,
        "description": description,
    }


def _is_key_value_table(table: dict[str, Any]) -> bool:
    rows = table.get("rows") or []
    if not rows:
        return False
    if any(len(row.get("cells") or []) > 2 for row in rows):
        return False
    return all(len(row.get("cells") or []) >= 2 for row in rows)


def _match_tables(ref_tables: list[dict], inc_tables: list[dict]) -> list[tuple[dict, dict | None]]:
    ref_line = [t for t in ref_tables if not _is_key_value_table(t)]
    inc_line = [t for t in inc_tables if not _is_key_value_table(t)]
    pairs: list[tuple[dict, dict | None]] = []
    used_inc: set[int] = set()

    for ref_table in ref_line:
        ref_page = ref_table.get("page_number", 1)
        best: dict | None = None
        best_score = 0.0
        for inc_table in inc_line:
            idx = inc_table.get("table_index", id(inc_table))
            if idx in used_inc:
                continue
            if inc_table.get("page_number", 1) != ref_page:
                continue
            ref_rows = ref_table.get("rows", [])
            inc_rows = inc_table.get("rows", [])
            if not ref_rows or not inc_rows:
                continue
            score = 1.0 - abs(len(ref_rows) - len(inc_rows)) / max(len(ref_rows), len(inc_rows))
            if score > best_score:
                best_score = score
                best = inc_table
        if best is not None:
            used_inc.add(best.get("table_index", id(best)))
        pairs.append((ref_table, best))

    for inc_table in inc_line:
        idx = inc_table.get("table_index", id(inc_table))
        if idx in used_inc:
            continue
        pairs.append(({ "rows": [], "page_number": inc_table.get("page_number", 1) }, inc_table))

    return pairs


def _row_label(cells: list[str]) -> str:
    return cells[0].strip() if cells else "Row"


def _format_row(cells: list[str]) -> str:
    return " | ".join(c.strip() for c in cells if c is not None)


def compare_tables_layer(
    ref_parsed: dict[str, Any],
    inc_parsed: dict[str, Any],
    normalize: Callable[[str], str],
) -> list[dict[str, Any]]:
    ref_tables = ref_parsed.get("tables") or []
    inc_tables = inc_parsed.get("tables") or []
    if not ref_tables and not inc_tables:
        return []

    diffs: list[dict[str, Any]] = []
    for ref_table, inc_table in _match_tables(ref_tables, inc_tables):
        ref_rows = ref_table.get("rows") or []
        inc_rows = (inc_table or {}).get("rows") or []
        page = ref_table.get("page_number") or (inc_table or {}).get("page_number") or 1

        ref_data = [r for r in ref_rows if not _is_header_row(r.get("cells", []), normalize)]
        inc_data = [r for r in inc_rows if not _is_header_row(r.get("cells", []), normalize)]

        inc_by_key: dict[str, dict] = {}
        inc_order: list[str] = []
        for row in inc_data:
            key = _normalize_row_key(row.get("cells", []), normalize)
            if not key:
                continue
            if key not in inc_by_key:
                inc_order.append(key)
            inc_by_key[key] = row

        ref_keys: list[str] = []
        for row in ref_data:
            key = _normalize_row_key(row.get("cells", []), normalize)
            if not key:
                continue
            ref_keys.append(key)
            ref_cells = row.get("cells", [])
            inc_row = inc_by_key.get(key)
            if not inc_row:
                diffs.append(
                    _make_table_diff(
                        page=row.get("page_number", page),
                        bbox=row.get("bbox"),
                        ref_val=_format_row(ref_cells),
                        inc_val=None,
                        description=f"Table row removed ({_row_label(ref_cells)})",
                    )
                )
                continue

            inc_cells = inc_row.get("cells", [])
            if normalize(_format_row(ref_cells)) != normalize(_format_row(inc_cells)):
                diffs.append(
                    _make_table_diff(
                        page=inc_row.get("page_number", page),
                        bbox=inc_row.get("bbox"),
                        ref_val=_format_row(ref_cells),
                        inc_val=_format_row(inc_cells),
                        description=f"Table row changed ({_row_label(ref_cells)})",
                    )
                )

        for key in inc_order:
            if key not in ref_keys:
                row = inc_by_key[key]
                diffs.append(
                    _make_table_diff(
                        page=row.get("page_number", page),
                        bbox=row.get("bbox"),
                        ref_val=None,
                        inc_val=_format_row(row.get("cells", [])),
                        description=f"Table row added ({_row_label(row.get('cells', []))})",
                    )
                )

    return diffs


def point_in_table_regions(bbox: list[float], tables: list[dict[str, Any]], page_num: int) -> bool:
    if len(bbox) < 4:
        return False
    cx = (bbox[0] + bbox[2]) / 2
    cy = (bbox[1] + bbox[3]) / 2
    for table in tables:
        if table.get("page_number", 1) != page_num:
            continue
        table_bbox = table.get("bbox") or []
        if len(table_bbox) < 4:
            continue
        if table_bbox[0] <= cx <= table_bbox[2] and table_bbox[1] <= cy <= table_bbox[3]:
            return True
    return False
