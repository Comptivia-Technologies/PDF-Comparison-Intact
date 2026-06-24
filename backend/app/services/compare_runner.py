import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from app.services.ai.providers import generate_comparison_summary
from app.services.azure.document_intelligence import analyze_pdf, has_text_layer, is_configured
from app.services.comparison.hybrid import compare_hybrid
from app.services.parsing.pdf_parser import parse_pdf, render_page_with_overlays
from app.services.storage.exports import create_export_id, save_export
from app.services.storage.templates import (
    load_baseline,
    load_baseline_adi,
    load_comparison_config,
    load_rules,
    refresh_baseline_adi,
    save_baseline_adi,
)


def _ensure_digital_pdf(ref_bytes: bytes, inc_bytes: bytes) -> None:
    if not has_text_layer(ref_bytes):
        raise HTTPException(
            status_code=400,
            detail="Baseline PDF has no text layer. Scanned/image PDFs are not supported yet.",
        )
    if not has_text_layer(inc_bytes):
        raise HTTPException(
            status_code=400,
            detail="Incoming PDF has no text layer. Scanned/image PDFs are not supported yet.",
        )


def _load_or_analyze_baseline_adi(slug: str, ref_bytes: bytes) -> dict[str, Any]:
    cached = load_baseline_adi(slug)
    if cached:
        return cached
    adi_doc = analyze_pdf(ref_bytes)
    save_baseline_adi(slug, adi_doc)
    return adi_doc


async def run_comparison(slug: str, incoming_bytes: bytes, incoming_filename: str) -> dict[str, Any]:
    if not is_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "Azure Document Intelligence is required. Set "
                "AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and AZURE_DOCUMENT_INTELLIGENCE_KEY."
            ),
        )

    ref_bytes = load_baseline(slug)
    rules = load_rules(slug)
    comparison_cfg = load_comparison_config(slug)

    _ensure_digital_pdf(ref_bytes, incoming_bytes)

    ref_parsed = parse_pdf(ref_bytes)
    inc_parsed = parse_pdf(incoming_bytes)

    try:
        ref_adi = await asyncio.to_thread(_load_or_analyze_baseline_adi, slug, ref_bytes)
        inc_adi = await asyncio.to_thread(analyze_pdf, incoming_bytes)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Azure Document Intelligence analysis failed: {exc}",
        ) from exc

    result = compare_hybrid(
        ref_parsed,
        inc_parsed,
        ref_adi,
        inc_adi,
        rules,
        comparison_cfg,
        ref_bytes,
        incoming_bytes,
    )
    ai_summary = await generate_comparison_summary(result["differences"])

    pages_with_diffs: dict[int, list] = {}
    for diff in result["differences"]:
        if diff.get("severity") != "ignored" and diff.get("page"):
            pages_with_diffs.setdefault(diff["page"], []).append(diff)

    export_id = create_export_id(slug, incoming_filename)
    export_path = save_export(
        export_id,
        slug,
        incoming_filename,
        incoming_bytes,
        {
            "differences": result["differences"],
            "summary": result["summary"],
            "scores": result["scores"],
            "ai_summary": ai_summary,
            "evidence": [],
        },
    )

    evidence: list[dict[str, Any]] = []
    for page_num, diffs in pages_with_diffs.items():
        filename = f"evidence_page_{page_num}.png"
        (export_path / filename).write_bytes(render_page_with_overlays(incoming_bytes, page_num, diffs))
        evidence.append({"page": page_num, "filename": filename})

    full_result = {
        "export_id": export_id,
        "slug": slug,
        "incoming_filename": incoming_filename,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "differences": result["differences"],
        "summary": result["summary"],
        "scores": result["scores"],
        "ai_summary": ai_summary,
        "evidence": evidence,
    }
    (export_path / "result.json").write_text(json.dumps(full_result, indent=2, default=str), encoding="utf-8")
    return full_result


async def refresh_template_baseline_adi(slug: str) -> dict[str, Any]:
    """Re-analyze baseline PDF and refresh cached ADI JSON."""
    if not is_configured():
        raise HTTPException(status_code=503, detail="Azure Document Intelligence is not configured.")
    try:
        return await asyncio.to_thread(refresh_baseline_adi, slug)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Azure analysis failed: {exc}") from exc
