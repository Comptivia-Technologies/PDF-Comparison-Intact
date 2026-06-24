import json
from datetime import datetime, timezone
from typing import Any

from app.services.ai.providers import generate_comparison_summary
from app.services.comparison.engine import compare_documents
from app.services.parsing.pdf_parser import parse_pdf, render_page_with_overlays
from app.services.storage.exports import create_export_id, save_export
from app.services.storage.templates import load_baseline, load_comparison_config, load_rules


async def run_comparison(slug: str, incoming_bytes: bytes, incoming_filename: str) -> dict[str, Any]:
    ref_bytes = load_baseline(slug)
    rules = load_rules(slug)
    comparison_cfg = load_comparison_config(slug)

    ref_parsed = parse_pdf(ref_bytes)
    inc_parsed = parse_pdf(incoming_bytes)

    result = compare_documents(ref_parsed, inc_parsed, rules, comparison_cfg, ref_bytes, incoming_bytes)
    ai_summary = await generate_comparison_summary(result["differences"])

    pages_with_diffs: dict[int, list] = {}
    for diff in result["differences"]:
        if diff.get("severity") != "ignored" and diff.get("page"):
            pages_with_diffs.setdefault(diff["page"], []).append(diff)

    page_count = inc_parsed.get("page_count") or 1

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
    for page_num in range(1, page_count + 1):
        diffs = pages_with_diffs.get(page_num, [])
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
