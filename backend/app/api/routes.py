from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from app.models.schemas import (
    ComparisonResult,
    ExportSummary,
    FieldRule,
    FieldRuleCreate,
    InboxProcessResult,
    TemplateInfo,
    TemplateNameUpdate,
)
from app.services.compare_runner import refresh_template_baseline_adi, run_comparison
from app.services.inbox_processor import process_inbox
from app.services.parsing.pdf_parser import render_page_thumbnail
from app.services.storage.exports import export_file_path, list_exports, load_export
from app.services.storage.templates import (
    add_rule,
    create_template,
    delete_rule,
    list_templates,
    load_baseline,
    load_rules,
    update_baseline,
    update_template_name,
)

router = APIRouter()


@router.get("/templates", response_model=list[TemplateInfo])
async def get_templates():
    return list_templates()


@router.post("/templates", response_model=TemplateInfo)
async def upload_template(
    slug: str,
    file: UploadFile = File(...),
    name: str | None = None,
):
    content = await file.read()
    return create_template(slug, content, name)


@router.put("/templates/{slug}/baseline", response_model=TemplateInfo)
async def replace_baseline(slug: str, file: UploadFile = File(...)):
    content = await file.read()
    return update_baseline(slug, content)


@router.patch("/templates/{slug}", response_model=TemplateInfo)
async def rename_template(slug: str, payload: TemplateNameUpdate):
    return update_template_name(slug, payload.name)


@router.get("/templates/{slug}/baseline/thumbnail/{page}")
async def get_baseline_thumbnail(slug: str, page: int):
    baseline = load_baseline(slug)
    thumb = render_page_thumbnail(baseline, page)
    return Response(content=thumb, media_type="image/png")


@router.post("/templates/{slug}/baseline/adi/refresh")
async def refresh_baseline_adi_cache(slug: str):
    """Re-run Azure Document Intelligence on baseline.pdf and refresh baseline_adi.json."""
    await refresh_template_baseline_adi(slug)
    return {"status": "ok", "slug": slug}


@router.get("/templates/{slug}/rules", response_model=list[FieldRule])
async def get_rules(slug: str):
    return load_rules(slug)


@router.post("/templates/{slug}/rules", response_model=list[FieldRule])
async def create_rule(slug: str, payload: FieldRuleCreate):
    return add_rule(slug, payload)


@router.delete("/templates/{slug}/rules/{index}", response_model=list[FieldRule])
async def remove_rule(slug: str, index: int):
    return delete_rule(slug, index)


@router.post("/compare", response_model=ComparisonResult)
async def compare(slug: str, file: UploadFile = File(...)):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    return await run_comparison(slug, content, file.filename or "incoming.pdf")


@router.post("/inbox/process", response_model=InboxProcessResult)
async def process_inbox_files(slug: str | None = None, filename: str | None = None):
    """Process pending PDFs in data/inbox/{slug}/. Omit slug to process all templates."""
    return await process_inbox(slug, filename)


@router.get("/exports", response_model=list[ExportSummary])
async def get_exports(limit: int = 50):
    return list_exports(limit)


@router.get("/exports/{export_id}", response_model=ComparisonResult)
async def get_export(export_id: str):
    return load_export(export_id)


@router.get("/exports/{export_id}/evidence/{page}")
async def get_evidence(export_id: str, page: int):
    path = export_file_path(export_id, f"evidence_page_{page}.png")
    return FileResponse(path, media_type="image/png")


@router.get("/exports/{export_id}/thumbnail/{page}")
async def get_thumbnail(export_id: str, page: int):
    incoming = export_file_path(export_id, "incoming.pdf")
    thumb = render_page_thumbnail(incoming.read_bytes(), page)
    return Response(content=thumb, media_type="image/png")
