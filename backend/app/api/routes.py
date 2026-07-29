import json

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.models.schemas import (
    ComparisonResult,
    ExportSummary,
    FieldRule,
    FieldRuleCreate,
    InboxProcessResult,
    InboxStatusResponse,
    RuleSuggestResponse,
    TemplateInfo,
    TemplateNameUpdate,
)
from app.services.ai.providers import ai_configured
from app.services.compare_runner import run_comparison
from app.services.inbox_processor import get_inbox_status, process_inbox
from app.services.parsing.adi_parser import get_page_count, get_page_layouts, load_adi_cache, load_or_parse_baseline
from app.services.rules.suggestions import suggest_rules_for_template
from app.services.storage.exports import export_file_path, list_exports, load_export
from app.services.storage.templates import (
    add_rule,
    create_template,
    delete_rule,
    get_template_or_404,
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
    template = create_template(slug, content, name)
    await load_or_parse_baseline(slug, content)
    return template


@router.put("/templates/{slug}/baseline", response_model=TemplateInfo)
async def replace_baseline(slug: str, file: UploadFile = File(...)):
    content = await file.read()
    template = update_baseline(slug, content)
    from app.services.parsing.adi_parser import refresh_baseline_adi_cache

    await refresh_baseline_adi_cache(slug, content)
    return template


@router.patch("/templates/{slug}", response_model=TemplateInfo)
async def rename_template(slug: str, payload: TemplateNameUpdate):
    return update_template_name(slug, payload.name)


@router.get("/templates/{slug}/baseline/pdf")
async def get_baseline_pdf(slug: str):
    baseline = get_template_or_404(slug)
    return FileResponse(
        baseline,
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-cache",
            "Content-Disposition": "inline",
        },
    )


@router.get("/templates/{slug}/baseline/pages")
async def get_baseline_pages(slug: str):
    cached = load_adi_cache(slug)
    if cached:
        return {"page_count": get_page_count(cached)}
    baseline = load_baseline(slug)
    parsed = await load_or_parse_baseline(slug, baseline)
    return {"page_count": get_page_count(parsed)}


@router.get("/templates/{slug}/baseline/layout")
async def get_baseline_layout(slug: str):
    cached = load_adi_cache(slug)
    if cached:
        return get_page_layouts(cached)
    baseline = load_baseline(slug)
    parsed = await load_or_parse_baseline(slug, baseline)
    return get_page_layouts(parsed)


@router.get("/templates/{slug}/rules", response_model=list[FieldRule])
async def get_rules(slug: str):
    return load_rules(slug)


@router.post("/templates/{slug}/rules", response_model=list[FieldRule])
async def create_rule(slug: str, payload: FieldRuleCreate):
    return add_rule(slug, payload)


@router.post("/templates/{slug}/rules/suggest", response_model=RuleSuggestResponse)
async def suggest_rules(slug: str):
    if not ai_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "Azure OpenAI is required for rule suggestions. "
                "Set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_DEPLOYMENT."
            ),
        )
    return await suggest_rules_for_template(slug)


@router.delete("/templates/{slug}/rules/{index}", response_model=list[FieldRule])
async def remove_rule(slug: str, index: int):
    return delete_rule(slug, index)


@router.post("/compare", response_model=ComparisonResult)
async def compare(slug: str, file: UploadFile = File(...)):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    return await run_comparison(slug, content, file.filename or "incoming.pdf")


@router.get("/templates/{slug}/inbox", response_model=InboxStatusResponse)
async def get_template_inbox(slug: str, year: int, month: int):
    """List PDFs and processed.log entries for data/inbox/{slug}/{year}/{month}/."""
    return get_inbox_status(slug, year, month)


@router.post("/inbox/process", response_model=InboxProcessResult)
async def process_inbox_files(
    year: int,
    month: int,
    slug: str | None = None,
    filename: str | None = None,
):
    """Process pending PDFs in data/inbox/{slug}/{year}/{month}/. Omit slug to process all templates."""
    return await process_inbox(slug, year, month, filename)


@router.get("/exports", response_model=list[ExportSummary])
async def get_exports(limit: int = 50):
    return list_exports(limit)


@router.get("/exports/{export_id}", response_model=ComparisonResult)
async def get_export(export_id: str):
    return load_export(export_id)


@router.get("/exports/{export_id}/pdf")
async def get_export_pdf(export_id: str):
    incoming = export_file_path(export_id, "incoming.pdf")
    return FileResponse(
        incoming,
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-cache",
            "Content-Disposition": "inline",
        },
    )


@router.get("/exports/{export_id}/pages")
async def get_export_pages(export_id: str):
    data = load_export(export_id)
    if data.get("page_count"):
        return {"page_count": data["page_count"]}
    incoming = export_file_path(export_id, "incoming.pdf")
    parsed_path = export_file_path(export_id, "adi_incoming.json")
    if parsed_path.is_file():
        parsed = json.loads(parsed_path.read_text(encoding="utf-8"))
        return {"page_count": get_page_count(parsed)}
    from app.services.parsing.adi_parser import parse_document

    parsed = await parse_document(incoming.read_bytes())
    return {"page_count": get_page_count(parsed)}


@router.get("/exports/{export_id}/layout")
async def get_export_layout(export_id: str):
    parsed_path = export_file_path(export_id, "adi_incoming.json")
    if not parsed_path.is_file():
        raise HTTPException(status_code=404, detail="Export layout not found")
    parsed = json.loads(parsed_path.read_text(encoding="utf-8"))
    return get_page_layouts(parsed)
