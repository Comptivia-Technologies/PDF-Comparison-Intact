import re
from typing import Any

import fitz

from app.core.config import settings

_POLYGON_RE = re.compile(r"[^a-z0-9]+")


def is_configured() -> bool:
    return bool(settings.azure_document_intelligence_endpoint and settings.azure_document_intelligence_key)


def has_text_layer(pdf_bytes: bytes, min_chars: int = 20) -> bool:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        chars = 0
        for page in doc:
            chars += len(page.get_text().strip())
            if chars >= min_chars:
                return True
        return chars > 0
    finally:
        doc.close()


def _polygon_bbox(polygon: list[float] | None) -> list[float] | None:
    if not polygon or len(polygon) < 4:
        return None
    xs = polygon[0::2]
    ys = polygon[1::2]
    return [min(xs), min(ys), max(xs), max(ys)]


def _region_bbox(regions: list[Any] | None) -> list[float] | None:
    if not regions:
        return None
    boxes = []
    page = 1
    for region in regions:
        page = getattr(region, "page_number", None) or page
        polygon = getattr(region, "polygon", None)
        bbox = _polygon_bbox(list(polygon) if polygon else None)
        if bbox:
            boxes.append(bbox)
    if not boxes:
        return None
    merged = [
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    ]
    return merged


def _region_page(regions: list[Any] | None, default: int = 1) -> int:
    if not regions:
        return default
    for region in regions:
        page = getattr(region, "page_number", None)
        if page:
            return int(page)
    return default


def normalize_field_key(key: str) -> str:
    return _POLYGON_RE.sub("", (key or "").lower())


def normalize_adi_result(result: Any, model_id: str) -> dict[str, Any]:
    fields: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    for kv in result.key_value_pairs or []:
        key_content = (kv.key.content if kv.key else "") or ""
        val_content = (kv.value.content if kv.value else "") or ""
        if not key_content.strip():
            continue
        key_norm = normalize_field_key(key_content)
        regions = (kv.value.bounding_regions if kv.value else None) or (
            kv.key.bounding_regions if kv.key else None
        )
        bbox = _region_bbox(regions)
        page = _region_page(regions)
        field_id = key_norm or key_content.strip().lower()
        if field_id in seen_keys:
            field_id = f"{field_id}_{len(fields)}"
        seen_keys.add(field_id)
        conf = None
        if kv.value and kv.value.confidence is not None:
            conf = float(kv.value.confidence)
        elif kv.key and kv.key.confidence is not None:
            conf = float(kv.key.confidence)
        fields.append(
            {
                "key": key_content.strip().rstrip(":"),
                "key_normalized": key_norm,
                "value": val_content.strip(),
                "confidence": conf,
                "page": page,
                "bbox": bbox,
                "source": "key_value_pair",
            }
        )

    paragraphs: list[dict[str, Any]] = []
    for idx, para in enumerate(result.paragraphs or []):
        content = (para.content or "").strip()
        if not content:
            continue
        bbox = _region_bbox(para.bounding_regions)
        page = _region_page(para.bounding_regions)
        paragraphs.append(
            {
                "index": idx,
                "content": content,
                "page": page,
                "bbox": bbox,
            }
        )

    tables: list[dict[str, Any]] = []
    for t_idx, table in enumerate(result.tables or []):
        cells = []
        for cell in table.cells or []:
            cells.append(
                {
                    "row": cell.row_index,
                    "col": cell.column_index,
                    "content": (cell.content or "").strip(),
                    "page": _region_page(cell.bounding_regions),
                    "bbox": _region_bbox(cell.bounding_regions),
                }
            )
        tables.append({"index": t_idx, "cells": cells})

    page_count = len(result.pages or []) or 1
    return {
        "model": model_id,
        "page_count": page_count,
        "fields": fields,
        "paragraphs": paragraphs,
        "tables": tables,
    }


def analyze_pdf(pdf_bytes: bytes, model_id: str | None = None) -> dict[str, Any]:
    if not is_configured():
        raise RuntimeError(
            "Azure Document Intelligence is not configured. "
            "Set AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and AZURE_DOCUMENT_INTELLIGENCE_KEY."
        )

    model = model_id or settings.azure_di_model
    from azure.ai.documentintelligence import DocumentIntelligenceClient
    from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
    from azure.core.credentials import AzureKeyCredential

    client = DocumentIntelligenceClient(
        settings.azure_document_intelligence_endpoint,
        AzureKeyCredential(settings.azure_document_intelligence_key),
    )
    poller = client.begin_analyze_document(
        model,
        AnalyzeDocumentRequest(bytes_source=pdf_bytes),
    )
    result = poller.result()
    return normalize_adi_result(result, model)
