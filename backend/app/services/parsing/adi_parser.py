import json
import uuid
from pathlib import Path
from typing import Any

from azure.ai.documentintelligence.models import AnalyzeResult

from app.services.azure.document_intelligence import analyze_pdf_document
from app.services.parsing.figure_crops import FIGURES_SUBDIR, figures_have_crops, save_figure_crops
from app.services.storage.paths import template_dir

ADI_CACHE_FILENAME = "adi_cache.json"
PARSER_SCHEMA_VERSION = 4


def _polygon_to_bbox(polygon: list[float] | None) -> list[float]:
    if not polygon or len(polygon) < 4:
        return [0.0, 0.0, 0.0, 0.0]
    xs = polygon[0::2]
    ys = polygon[1::2]
    return [float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))]


def _region_bbox(region: Any) -> list[float]:
    polygon = getattr(region, "polygon", None) or []
    if polygon and hasattr(polygon[0], "x"):
        flat: list[float] = []
        for point in polygon:
            flat.extend([float(point.x), float(point.y)])
        return _polygon_to_bbox(flat)
    return _polygon_to_bbox(list(polygon))


def _make_block(
    content: str,
    bbox: list[float],
    page_num: int,
    *,
    block_type: str = "text",
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    block: dict[str, Any] = {
        "id": f"b{uuid.uuid4().hex[:8]}",
        "type": block_type,
        "bbox": bbox,
        "content": content,
        "words": [],
        "segments": [{"text": content, "bbox": bbox}],
        "font": {},
        "page_number": page_num,
    }
    if meta:
        block.update(meta)
    return block


def _union_bbox(boxes: list[list[float]]) -> list[float]:
    valid = [b for b in boxes if len(b) >= 4]
    if not valid:
        return [0.0, 0.0, 0.0, 0.0]
    return [
        min(b[0] for b in valid),
        min(b[1] for b in valid),
        max(b[2] for b in valid),
        max(b[3] for b in valid),
    ]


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


def _overlap_ratio(inner: list[float], outer: list[float]) -> float:
    area = _bbox_area(inner)
    if area <= 0:
        return 0.0
    return _bbox_intersection(inner, outer) / area


def _is_duplicate_block(candidate: dict[str, Any], kept: dict[str, Any]) -> bool:
    c_content = (candidate.get("content") or "").strip().lower()
    k_content = (kept.get("content") or "").strip().lower()
    if not c_content or not k_content:
        return False
    c_bbox = candidate.get("bbox") or []
    k_bbox = kept.get("bbox") or []
    if c_content == k_content and _bbox_iou(c_bbox, k_bbox) > 0.2:
        return True
    if c_content in k_content and (_bbox_iou(c_bbox, k_bbox) > 0.25 or _overlap_ratio(c_bbox, k_bbox) > 0.5):
        return True
    if k_content in c_content and _overlap_ratio(k_bbox, c_bbox) > 0.5:
        return False
    if _bbox_iou(c_bbox, k_bbox) > 0.65:
        return True
    return False


def dedupe_blocks(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not blocks:
        return []
    sorted_blocks = sorted(blocks, key=lambda b: _bbox_area(b.get("bbox", [])), reverse=True)
    kept: list[dict[str, Any]] = []
    for block in sorted_blocks:
        content = (block.get("content") or "").strip()
        if not content:
            continue
        if any(_is_duplicate_block(block, existing) for existing in kept):
            continue
        kept.append(block)
    return kept


def _collect_table_cell_bboxes(result: AnalyzeResult) -> dict[int, list[list[float]]]:
    by_page: dict[int, list[list[float]]] = {}
    for table in result.tables or []:
        for cell in table.cells or []:
            for region in cell.bounding_regions or []:
                page_num = region.page_number or 1
                by_page.setdefault(page_num, []).append(_region_bbox(region))
    return by_page


def _paragraph_in_table(bbox: list[float], table_bboxes: list[list[float]], threshold: float = 0.55) -> bool:
    if not table_bboxes or len(bbox) < 4:
        return False
    cx, cy = _bbox_center(bbox)
    for cell_bbox in table_bboxes:
        if _overlap_ratio(bbox, cell_bbox) >= threshold:
            return True
        if cell_bbox[0] <= cx <= cell_bbox[2] and cell_bbox[1] <= cy <= cell_bbox[3]:
            if _overlap_ratio(bbox, cell_bbox) >= 0.35:
                return True
    return False


def _extract_tables(result: AnalyzeResult) -> list[dict[str, Any]]:
    tables: list[dict[str, Any]] = []
    for table_index, table in enumerate(result.tables or []):
        rows_by_index: dict[int, dict[int, Any]] = {}
        for cell in table.cells or []:
            if cell.row_index is None or cell.column_index is None:
                continue
            rows_by_index.setdefault(cell.row_index, {})[cell.column_index] = cell

        rows: list[dict[str, Any]] = []
        for row_index in sorted(rows_by_index):
            cols = rows_by_index[row_index]
            max_col = max(cols)
            cells: list[str] = []
            bboxes: list[list[float]] = []
            page_num = 1
            for col_index in range(max_col + 1):
                cell = cols.get(col_index)
                if not cell:
                    cells.append("")
                    continue
                cells.append((cell.content or "").strip())
                for region in cell.bounding_regions or []:
                    page_num = region.page_number or page_num
                    bboxes.append(_region_bbox(region))

            if not any(cells):
                continue
            rows.append(
                {
                    "row_index": row_index,
                    "cells": cells,
                    "bbox": _union_bbox(bboxes),
                    "page_number": page_num,
                }
            )

        if not rows:
            continue
        tables.append(
            {
                "table_index": table_index,
                "page_number": rows[0]["page_number"],
                "bbox": _union_bbox([row["bbox"] for row in rows]),
                "rows": rows,
            }
        )
    return tables


def _extract_figures(result: AnalyzeResult) -> list[dict[str, Any]]:
    figures: list[dict[str, Any]] = []
    for figure_index, figure in enumerate(result.figures or []):
        bboxes: list[list[float]] = []
        page_num = 1
        for region in figure.bounding_regions or []:
            page_num = region.page_number or page_num
            bboxes.append(_region_bbox(region))

        caption = ""
        if figure.caption and figure.caption.content:
            caption = figure.caption.content.strip()

        figures.append(
            {
                "figure_index": figure_index,
                "id": figure.id or f"fig-{figure_index + 1}",
                "page_number": page_num,
                "bbox": _union_bbox(bboxes) if bboxes else [0.0, 0.0, 0.0, 0.0],
                "caption": caption or None,
            }
        )
    return figures


def convert_adi_result(result: AnalyzeResult) -> dict[str, Any]:
    pages_meta: dict[int, dict[str, Any]] = {}
    for page in result.pages or []:
        page_num = page.page_number or 1
        pages_meta[page_num] = {
            "page_number": page_num,
            "width": float(page.width or 612),
            "height": float(page.height or 792),
            "unit": getattr(page, "unit", None) or "inch",
            "blocks": [],
        }

    if not pages_meta:
        pages_meta[1] = {"page_number": 1, "width": 612.0, "height": 792.0, "unit": "inch", "blocks": []}

    table_cell_bboxes = _collect_table_cell_bboxes(result)
    tables = _extract_tables(result)
    figures = _extract_figures(result)

    for paragraph in result.paragraphs or []:
        content = (paragraph.content or "").strip()
        if not content:
            continue
        regions = paragraph.bounding_regions or []
        if not regions:
            pages_meta.setdefault(1, {"page_number": 1, "width": 612.0, "height": 792.0, "unit": "inch", "blocks": []})
            pages_meta[1]["blocks"].append(_make_block(content, [0.0, 0.0, 0.0, 0.0], 1))
            continue

        region = regions[0]
        page_num = region.page_number or 1
        bbox = _region_bbox(region)
        if _paragraph_in_table(bbox, table_cell_bboxes.get(page_num, [])):
            continue

        pages_meta.setdefault(
            page_num,
            {"page_number": page_num, "width": 612.0, "height": 792.0, "unit": "inch", "blocks": []},
        )
        pages_meta[page_num]["blocks"].append(_make_block(content, bbox, page_num))

    for page in pages_meta.values():
        page["blocks"] = dedupe_blocks(page.get("blocks", []))

    pages = [pages_meta[num] for num in sorted(pages_meta)]
    return {
        "schema_version": PARSER_SCHEMA_VERSION,
        "page_count": len(pages),
        "pages": pages,
        "tables": tables,
        "figures": figures,
        "source": "azure_document_intelligence",
    }


async def parse_document(pdf_bytes: bytes, *, figures_dir: Path | None = None) -> dict[str, Any]:
    analyze = await analyze_pdf_document(pdf_bytes)
    parsed = convert_adi_result(analyze.result)
    if figures_dir is not None and parsed.get("figures"):
        parsed = await save_figure_crops(parsed, analyze, figures_dir)
    return parsed


async def parse_baseline_document(slug: str, pdf_bytes: bytes) -> dict[str, Any]:
    parsed = await parse_document(pdf_bytes, figures_dir=template_dir(slug) / FIGURES_SUBDIR)
    save_adi_cache(slug, parsed)
    return parsed


def get_page_count(parsed: dict[str, Any]) -> int:
    return int(parsed.get("page_count") or len(parsed.get("pages", [])) or 1)


def get_page_layouts(parsed: dict[str, Any]) -> dict[str, Any]:
    pages: list[dict[str, Any]] = []
    for index, page in enumerate(parsed.get("pages") or []):
        pages.append(
            {
                "page_number": int(page.get("page_number") or index + 1),
                "width": float(page.get("width") or 8.5),
                "height": float(page.get("height") or 11.0),
                "unit": page.get("unit") or "inch",
            }
        )
    if not pages:
        pages.append({"page_number": 1, "width": 8.5, "height": 11.0, "unit": "inch"})
    return {"page_count": get_page_count(parsed), "pages": pages}


def adi_cache_path(slug: str) -> Path:
    return template_dir(slug) / ADI_CACHE_FILENAME


def save_adi_cache(slug: str, parsed: dict[str, Any]) -> None:
    adi_cache_path(slug).write_text(json.dumps(parsed, indent=2), encoding="utf-8")


def load_adi_cache(slug: str) -> dict[str, Any] | None:
    path = adi_cache_path(slug)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


async def load_or_parse_baseline(slug: str, pdf_bytes: bytes) -> dict[str, Any]:
    cached = load_adi_cache(slug)
    base = template_dir(slug)
    if (
        cached
        and cached.get("schema_version") == PARSER_SCHEMA_VERSION
        and figures_have_crops(base, cached)
    ):
        return cached
    return await parse_baseline_document(slug, pdf_bytes)


async def refresh_baseline_adi_cache(slug: str, pdf_bytes: bytes) -> dict[str, Any]:
    return await parse_baseline_document(slug, pdf_bytes)
