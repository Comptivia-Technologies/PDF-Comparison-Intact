import json
from datetime import datetime, timezone
from typing import Any

from app.services.ai.providers import generate_comparison_summary
from app.services.comparison.engine import compare_documents
from app.services.parsing.adi_parser import get_page_count, load_or_parse_baseline, parse_document
from app.services.storage.exports import create_export_id, save_export
from app.services.storage.paths import exports_root, template_dir
from app.services.storage.templates import load_baseline, load_comparison_config, load_rules


async def run_comparison(slug: str, incoming_bytes: bytes, incoming_filename: str) -> dict[str, Any]:
    ref_bytes = load_baseline(slug)
    rules = load_rules(slug)
    comparison_cfg = load_comparison_config(slug)

    export_id = create_export_id(slug, incoming_filename)
    export_path = exports_root() / export_id
    export_path.mkdir(parents=True, exist_ok=True)

    ref_parsed = await load_or_parse_baseline(slug, ref_bytes)
    inc_parsed = await parse_document(incoming_bytes, figures_dir=export_path / "figures")

    comparison_cfg = {
        **comparison_cfg,
        "ref_figure_assets_dir": str(template_dir(slug)),
        "inc_figure_assets_dir": str(export_path),
    }

    result = compare_documents(ref_parsed, inc_parsed, rules, comparison_cfg)
    ai_summary = await generate_comparison_summary(result["differences"])

    page_count = get_page_count(inc_parsed)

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

    # Store incoming ADI parse for debugging / future use
    (export_path / "adi_incoming.json").write_text(
        json.dumps(inc_parsed, indent=2, default=str),
        encoding="utf-8",
    )

    full_result = {
        "export_id": export_id,
        "slug": slug,
        "incoming_filename": incoming_filename,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "differences": result["differences"],
        "summary": result["summary"],
        "scores": result["scores"],
        "ai_summary": ai_summary,
        "evidence": [],
        "page_count": page_count,
    }
    (export_path / "result.json").write_text(json.dumps(full_result, indent=2, default=str), encoding="utf-8")
    return full_result
