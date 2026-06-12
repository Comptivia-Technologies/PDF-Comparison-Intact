from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.database import get_db
from app.models.schemas import (
    AISuggestionResponse,
    AuditLogEntry,
    DashboardStats,
    DocumentTypeCreate,
    DocumentTypeResponse,
    DocumentTypeUpdate,
    FieldRuleCreate,
    FieldRuleResponse,
    JobResponse,
    SuggestionStatus,
    TemplateResponse,
)
from app.services.audit import log_action
from app.services.gridfs import download_file, upload_file
from app.services.inbox import ensure_inbox_folder, inbox_path_display
from app.services.parsing.pdf_parser import parse_pdf, render_page_thumbnail
from app.services.pipeline import run_comparison_pipeline

router = APIRouter()


def _oid(id_str: str) -> ObjectId:
    try:
        return ObjectId(id_str)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid ID") from exc


def _serialize_doc_type(doc: dict) -> DocumentTypeResponse:
    return DocumentTypeResponse(
        id=str(doc["_id"]),
        name=doc["name"],
        slug=doc["slug"],
        description=doc.get("description", ""),
        comparison=doc.get("comparison", {}),
        ocr=doc.get("ocr", {}),
        ai=doc.get("ai", {}),
        template_id=doc.get("template_id"),
        inbox_path=inbox_path_display(doc["slug"]),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


@router.get("/dashboard/stats", response_model=DashboardStats)
async def dashboard_stats():
    db = get_db()
    total = await db.comparison_jobs.count_documents({})
    completed = await db.comparison_jobs.count_documents({"status": "completed"})
    failed = await db.comparison_jobs.count_documents({"status": "failed"})
    pending = await db.comparison_jobs.count_documents({"status": {"$in": ["pending", "processing"]}})
    doc_types = await db.document_types.count_documents({})

    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    recent_results = await db.comparison_results.find({"created_at": {"$gte": today}}).to_list(500)
    critical = sum(r.get("summary", {}).get("critical", 0) for r in recent_results)

    return DashboardStats(
        total_jobs=total,
        completed_jobs=completed,
        failed_jobs=failed,
        pending_jobs=pending,
        critical_diffs_today=critical,
        document_types=doc_types,
        pass_rate=round((completed - failed) / total * 100, 1) if total else 0,
    )


@router.get("/document-types", response_model=list[DocumentTypeResponse])
async def list_document_types():
    db = get_db()
    docs = await db.document_types.find().sort("name", 1).to_list(100)
    return [_serialize_doc_type(d) for d in docs]


@router.post("/document-types", response_model=DocumentTypeResponse)
async def create_document_type(payload: DocumentTypeCreate):
    db = get_db()
    existing = await db.document_types.find_one({"slug": payload.slug})
    if existing:
        raise HTTPException(status_code=409, detail="Slug already exists")
    now = datetime.now(timezone.utc)
    doc = {
        "name": payload.name,
        "slug": payload.slug,
        "description": payload.description,
        "comparison": payload.comparison.model_dump(),
        "ocr": payload.ocr.model_dump(),
        "ai": payload.ai.model_dump(),
        "template_id": None,
        "created_at": now,
        "updated_at": now,
    }
    result = await db.document_types.insert_one(doc)
    doc["_id"] = result.inserted_id
    inbox_folder = ensure_inbox_folder(payload.slug)
    await log_action(
        "admin",
        "create",
        "document_type",
        str(result.inserted_id),
        {"name": payload.name, "inbox_path": str(inbox_folder)},
    )
    return _serialize_doc_type(doc)


@router.get("/document-types/{type_id}", response_model=DocumentTypeResponse)
async def get_document_type(type_id: str):
    db = get_db()
    doc = await db.document_types.find_one({"_id": _oid(type_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Document type not found")
    return _serialize_doc_type(doc)


@router.patch("/document-types/{type_id}", response_model=DocumentTypeResponse)
async def update_document_type(type_id: str, payload: DocumentTypeUpdate):
    db = get_db()
    updates: dict[str, Any] = {"updated_at": datetime.now(timezone.utc)}
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.description is not None:
        updates["description"] = payload.description
    if payload.comparison is not None:
        updates["comparison"] = payload.comparison.model_dump()
    if payload.ocr is not None:
        updates["ocr"] = payload.ocr.model_dump()
    if payload.ai is not None:
        updates["ai"] = payload.ai.model_dump()

    doc = await db.document_types.find_one_and_update(
        {"_id": _oid(type_id)}, {"$set": updates}, return_document=True
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document type not found")
    await log_action("admin", "update", "document_type", type_id)
    return _serialize_doc_type(doc)


@router.delete("/document-types/{type_id}")
async def delete_document_type(type_id: str):
    db = get_db()
    result = await db.document_types.delete_one({"_id": _oid(type_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Document type not found")
    await db.field_rules.delete_many({"document_type_id": type_id})
    await log_action("admin", "delete", "document_type", type_id)
    return {"ok": True}


@router.get("/document-types/{type_id}/rules", response_model=list[FieldRuleResponse])
async def list_field_rules(type_id: str):
    db = get_db()
    rules = await db.field_rules.find({"document_type_id": type_id, "is_active": True}).sort("priority", 1).to_list(200)
    return [
        FieldRuleResponse(
            id=str(r["_id"]),
            document_type_id=r["document_type_id"],
            rule_type=r["rule_type"],
            pattern=r.get("pattern", r.get("label", "")),
            label=r.get("label"),
            page=r.get("page"),
            region=r.get("region"),
            scope=r.get("scope", "value_fields"),
            action=r.get("action", "ignore"),
            priority=r.get("priority", 10),
            version=r.get("version", 1),
            source=r.get("source", "manual"),
            is_active=r.get("is_active", True),
            created_at=r["created_at"],
        )
        for r in rules
    ]


@router.post("/document-types/{type_id}/rules", response_model=FieldRuleResponse)
async def create_field_rule(type_id: str, payload: FieldRuleCreate):
    db = get_db()
    doc_type = await db.document_types.find_one({"_id": _oid(type_id)})
    if not doc_type:
        raise HTTPException(status_code=404, detail="Document type not found")

    pattern = payload.pattern or payload.label or ""
    doc = {
        "document_type_id": type_id,
        "rule_type": payload.rule_type.value,
        "pattern": pattern,
        "label": payload.label,
        "page": payload.page,
        "region": payload.region,
        "scope": payload.scope,
        "action": payload.action.value,
        "priority": payload.priority,
        "version": 1,
        "source": "manual",
        "is_active": True,
        "created_at": datetime.now(timezone.utc),
    }
    result = await db.field_rules.insert_one(doc)
    await log_action("admin", "create", "field_rule", str(result.inserted_id), {"type_id": type_id})
    return FieldRuleResponse(
        id=str(result.inserted_id),
        document_type_id=type_id,
        rule_type=payload.rule_type,
        pattern=pattern,
        label=payload.label,
        page=payload.page,
        region=payload.region,
        scope=payload.scope,
        action=payload.action,
        priority=payload.priority,
        version=1,
        source="manual",
        is_active=True,
        created_at=doc["created_at"],
    )


@router.delete("/rules/{rule_id}")
async def delete_field_rule(rule_id: str):
    db = get_db()
    await db.field_rules.update_one({"_id": _oid(rule_id)}, {"$set": {"is_active": False}})
    await log_action("admin", "deactivate", "field_rule", rule_id)
    return {"ok": True}


@router.post("/document-types/{type_id}/template", response_model=TemplateResponse)
async def upload_template(type_id: str, file: UploadFile = File(...)):
    db = get_db()
    doc_type = await db.document_types.find_one({"_id": _oid(type_id)})
    if not doc_type:
        raise HTTPException(status_code=404, detail="Document type not found")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    parsed = parse_pdf(content)
    file_id = await upload_file(content, file.filename or "template.pdf", {"document_type_id": type_id, "role": "template"})

    await db.templates.update_many({"document_type_id": type_id}, {"$set": {"is_active": False}})

    existing_count = await db.templates.count_documents({"document_type_id": type_id})
    template_doc = {
        "document_type_id": type_id,
        "filename": file.filename or "template.pdf",
        "gridfs_file_id": file_id,
        "version": existing_count + 1,
        "is_active": True,
        "page_count": parsed["page_count"],
        "created_at": datetime.now(timezone.utc),
    }
    result = await db.templates.insert_one(template_doc)
    template_id = str(result.inserted_id)
    await db.document_types.update_one(
        {"_id": _oid(type_id)},
        {"$set": {"template_id": template_id, "updated_at": datetime.now(timezone.utc)}},
    )
    await log_action("admin", "upload", "template", template_id, {"filename": file.filename})
    return TemplateResponse(
        id=template_id,
        document_type_id=type_id,
        filename=template_doc["filename"],
        version=template_doc["version"],
        is_active=True,
        page_count=parsed["page_count"],
        gridfs_file_id=file_id,
        created_at=template_doc["created_at"],
    )


@router.get("/jobs", response_model=list[JobResponse])
async def list_jobs(limit: int = 50):
    db = get_db()
    jobs = await db.comparison_jobs.find().sort("created_at", -1).limit(limit).to_list(limit)
    responses = []
    for job in jobs:
        doc_type = await db.document_types.find_one({"_id": ObjectId(job["document_type_id"])})
        responses.append(
            JobResponse(
                id=str(job["_id"]),
                document_type_id=job["document_type_id"],
                document_type_name=doc_type["name"] if doc_type else None,
                template_id=job.get("template_id"),
                status=job["status"],
                stages=job.get("stages", []),
                incoming_filename=job.get("incoming_filename"),
                summary=job.get("summary"),
                error=job.get("error"),
                created_at=job["created_at"],
                completed_at=job.get("completed_at"),
            )
        )
    return responses


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(job_id: str):
    db = get_db()
    job = await db.comparison_jobs.find_one({"_id": _oid(job_id)})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    doc_type = await db.document_types.find_one({"_id": ObjectId(job["document_type_id"])})
    return JobResponse(
        id=str(job["_id"]),
        document_type_id=job["document_type_id"],
        document_type_name=doc_type["name"] if doc_type else None,
        template_id=job.get("template_id"),
        status=job["status"],
        stages=job.get("stages", []),
        incoming_filename=job.get("incoming_filename"),
        summary=job.get("summary"),
        error=job.get("error"),
        created_at=job["created_at"],
        completed_at=job.get("completed_at"),
    )


@router.post("/jobs/compare", response_model=JobResponse)
async def create_comparison(
    document_type_id: str,
    file: UploadFile = File(...),
    triggered_by: str = "ui",
):
    db = get_db()
    doc_type = await db.document_types.find_one({"_id": _oid(document_type_id)})
    if not doc_type:
        raise HTTPException(status_code=404, detail="Document type not found")
    if not doc_type.get("template_id"):
        raise HTTPException(status_code=400, detail="No template configured for this document type")

    template = await db.templates.find_one({"_id": ObjectId(doc_type["template_id"]), "is_active": True})
    if not template:
        raise HTTPException(status_code=400, detail="Active template not found")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    file_id = await upload_file(content, file.filename or "incoming.pdf", {"document_type_id": document_type_id, "role": "incoming"})
    rules_count = await db.field_rules.count_documents({"document_type_id": document_type_id, "is_active": True})

    job_doc = {
        "document_type_id": document_type_id,
        "template_id": str(template["_id"]),
        "incoming_file_id": file_id,
        "incoming_filename": file.filename or "incoming.pdf",
        "status": "pending",
        "stages": [],
        "triggered_by": triggered_by,
        "rules_version": rules_count,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    result = await db.comparison_jobs.insert_one(job_doc)
    job_id = str(result.inserted_id)

    import asyncio
    asyncio.create_task(run_comparison_pipeline(job_id))

    await log_action(triggered_by, "create", "comparison_job", job_id, {"filename": file.filename})
    return JobResponse(
        id=job_id,
        document_type_id=document_type_id,
        document_type_name=doc_type["name"],
        template_id=str(template["_id"]),
        status="pending",
        stages=[],
        incoming_filename=file.filename,
        summary=None,
        error=None,
        created_at=job_doc["created_at"],
        completed_at=None,
    )


@router.get("/jobs/{job_id}/result")
async def get_job_result(job_id: str):
    db = get_db()
    result = await db.comparison_results.find_one({"job_id": job_id})
    if not result:
        raise HTTPException(status_code=404, detail="Result not found")
    result["id"] = str(result.pop("_id"))
    return result


@router.get("/files/{file_id}")
async def get_file(file_id: str):
    from fastapi.responses import Response

    content, metadata = await download_file(file_id)
    filename = metadata.get("filename", "file")
    media = "application/pdf"
    if filename.endswith(".png"):
        media = "image/png"
    return Response(content=content, media_type=media, headers={"Content-Disposition": f'inline; filename="{filename}"'})


@router.get("/jobs/{job_id}/thumbnail/{page}")
async def job_thumbnail(job_id: str, page: int):
    from fastapi.responses import Response

    db = get_db()
    job = await db.comparison_jobs.find_one({"_id": _oid(job_id)})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    content, _ = await download_file(job["incoming_file_id"])
    thumb = render_page_thumbnail(content, page)
    return Response(content=thumb, media_type="image/png")


@router.get("/ai-suggestions", response_model=list[AISuggestionResponse])
async def list_ai_suggestions(document_type_id: str | None = None, status: str = "pending"):
    db = get_db()
    query: dict[str, Any] = {"status": status}
    if document_type_id:
        query["document_type_id"] = document_type_id
    suggestions = await db.ai_suggestions.find(query).sort("confidence", -1).to_list(100)
    return [
        AISuggestionResponse(
            id=str(s["_id"]),
            document_type_id=s["document_type_id"],
            suggested_rule=s["suggested_rule"],
            confidence=s["confidence"],
            provider=s.get("provider", "unknown"),
            status=SuggestionStatus(s["status"]),
            created_at=s["created_at"],
        )
        for s in suggestions
    ]


@router.post("/ai-suggestions/{suggestion_id}/approve")
async def approve_suggestion(suggestion_id: str):
    db = get_db()
    suggestion = await db.ai_suggestions.find_one({"_id": _oid(suggestion_id)})
    if not suggestion:
        raise HTTPException(status_code=404, detail="Suggestion not found")

    rule = suggestion["suggested_rule"]
    rule_doc = {
        "document_type_id": suggestion["document_type_id"],
        "rule_type": rule.get("rule_type", "label_proximity"),
        "pattern": rule.get("label", rule.get("pattern", "")),
        "label": rule.get("label"),
        "scope": "value_fields",
        "action": "ignore",
        "priority": 10,
        "version": 1,
        "source": "ai_promoted",
        "is_active": True,
        "created_at": datetime.now(timezone.utc),
    }
    rule_result = await db.field_rules.insert_one(rule_doc)
    await db.ai_suggestions.update_one({"_id": _oid(suggestion_id)}, {"$set": {"status": "approved"}})
    await log_action("admin", "approve", "ai_suggestion", suggestion_id, {"rule_id": str(rule_result.inserted_id)})
    return {"ok": True, "rule_id": str(rule_result.inserted_id)}


@router.post("/ai-suggestions/{suggestion_id}/reject")
async def reject_suggestion(suggestion_id: str):
    db = get_db()
    await db.ai_suggestions.update_one({"_id": _oid(suggestion_id)}, {"$set": {"status": "rejected"}})
    await log_action("admin", "reject", "ai_suggestion", suggestion_id)
    return {"ok": True}


@router.get("/audit-log", response_model=list[AuditLogEntry])
async def audit_log(limit: int = 100):
    db = get_db()
    entries = await db.audit_log.find().sort("created_at", -1).limit(limit).to_list(limit)
    return [
        AuditLogEntry(
            id=str(e["_id"]),
            actor=e["actor"],
            action=e["action"],
            entity=e["entity"],
            entity_id=e.get("entity_id"),
            metadata=e.get("metadata", {}),
            created_at=e["created_at"],
        )
        for e in entries
    ]
