from datetime import datetime, timezone
from typing import Any

from bson import ObjectId

from app.core.database import get_db
from app.models.schemas import JobStatus
from app.services.ai.providers import generate_comparison_summary, suggest_dynamic_fields
from app.services.audit import log_action
from app.services.comparison.engine import compare_documents
from app.services.gridfs import download_file, upload_file
from app.services.parsing.pdf_parser import parse_pdf, render_page_with_overlays


async def _update_job(job_id: str, **fields: Any) -> None:
    db = get_db()
    fields["updated_at"] = datetime.now(timezone.utc)
    await db.comparison_jobs.update_one({"_id": ObjectId(job_id)}, {"$set": fields})


async def _append_stage(job_id: str, stage: str, status: str, detail: str = "") -> None:
    db = get_db()
    await db.comparison_jobs.update_one(
        {"_id": ObjectId(job_id)},
        {
            "$push": {
                "stages": {
                    "stage": stage,
                    "status": status,
                    "detail": detail,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            }
        },
    )


async def run_comparison_pipeline(job_id: str) -> None:
    db = get_db()
    try:
        await _update_job(job_id, status=JobStatus.PROCESSING.value)
        job = await db.comparison_jobs.find_one({"_id": ObjectId(job_id)})
        if not job:
            return

        doc_type = await db.document_types.find_one({"_id": ObjectId(job["document_type_id"])})
        template = await db.templates.find_one({"_id": ObjectId(job["template_id"])})
        if not doc_type or not template:
            await _update_job(job_id, status=JobStatus.FAILED.value, error="Template or document type not found")
            return

        rules = await db.field_rules.find(
            {"document_type_id": job["document_type_id"], "is_active": True}
        ).to_list(500)

        comparison_cfg = doc_type.get("comparison", {})
        ai_cfg = doc_type.get("ai", {})

        await _append_stage(job_id, "download", "running", "Loading PDF files")
        ref_content, ref_meta = await download_file(template["gridfs_file_id"])
        inc_content, inc_meta = await download_file(job["incoming_file_id"])

        await _append_stage(job_id, "parse", "running", "Parsing documents")
        ref_parsed = parse_pdf(ref_content)
        inc_parsed = parse_pdf(inc_content)

        await db.parsed_documents.insert_many(
            [
                {
                    "job_id": job_id,
                    "role": "reference",
                    "pages": ref_parsed["pages"],
                    "page_count": ref_parsed["page_count"],
                    "created_at": datetime.now(timezone.utc),
                },
                {
                    "job_id": job_id,
                    "role": "incoming",
                    "pages": inc_parsed["pages"],
                    "page_count": inc_parsed["page_count"],
                    "created_at": datetime.now(timezone.utc),
                },
            ]
        )

        await _append_stage(job_id, "compare", "running", "Running multi-layer comparison")
        result = compare_documents(ref_parsed, inc_parsed, rules, comparison_cfg, ref_content, inc_content)

        await _append_stage(job_id, "ai_summary", "running", "Generating AI summary")
        ai_summary = await generate_comparison_summary(result["differences"], ai_cfg)

        await _append_stage(job_id, "evidence", "running", "Rendering visual evidence")
        evidence_ids = []
        pages_with_diffs: dict[int, list] = {}
        for diff in result["differences"]:
            if diff.get("severity") != "ignored" and diff.get("page"):
                pages_with_diffs.setdefault(diff["page"], []).append(diff)

        for page_num, diffs in pages_with_diffs.items():
            overlay = render_page_with_overlays(inc_content, page_num, diffs)
            eid = await upload_file(
                overlay,
                f"evidence_{job_id}_p{page_num}.png",
                {"job_id": job_id, "page": page_num, "type": "evidence"},
            )
            evidence_ids.append({"page": page_num, "file_id": eid})

        result_doc = {
            "job_id": job_id,
            "differences": result["differences"],
            "summary": result["summary"],
            "scores": result["scores"],
            "ai_summary": ai_summary,
            "evidence": evidence_ids,
            "rules_version": job.get("rules_version"),
            "created_at": datetime.now(timezone.utc),
        }
        insert_result = await db.comparison_results.insert_one(result_doc)

        await _update_job(
            job_id,
            status=JobStatus.COMPLETED.value,
            summary=result["summary"],
            result_id=str(insert_result.inserted_id),
            completed_at=datetime.now(timezone.utc),
        )
        await _append_stage(job_id, "complete", "done", "Comparison finished")

        await log_action(
            "system",
            "comparison_completed",
            "comparison_job",
            job_id,
            {"passed": result["summary"]["passed"], "critical": result["summary"]["critical"]},
        )

        suggestions = await suggest_dynamic_fields(ref_parsed["pages"], ai_cfg)
        for s in suggestions:
            existing = await db.ai_suggestions.find_one(
                {
                    "document_type_id": job["document_type_id"],
                    "suggested_rule.label": s["suggested_rule"].get("label"),
                    "status": "pending",
                }
            )
            if not existing:
                await db.ai_suggestions.insert_one(
                    {
                        "document_type_id": job["document_type_id"],
                        "suggested_rule": s["suggested_rule"],
                        "confidence": s["confidence"],
                        "provider": s["provider"],
                        "reason": s.get("reason", ""),
                        "status": "pending",
                        "created_at": datetime.now(timezone.utc),
                    }
                )

    except Exception as exc:
        await _update_job(job_id, status=JobStatus.FAILED.value, error=str(exc))
        await _append_stage(job_id, "error", "failed", str(exc))
