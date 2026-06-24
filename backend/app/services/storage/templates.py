import json
import re
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.models.schemas import ComparisonConfig, FieldRuleCreate, TemplateInfo
from app.services.rules.engine import normalize_rule
from app.services.storage.paths import (
    BASELINE_ADI_FILENAME,
    BASELINE_FILENAME,
    META_FILENAME,
    RULES_FILENAME,
    inbox_dir,
    template_dir,
    templates_root,
)

SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

def _slug_display_name(slug: str) -> str:
    return slug.replace("_", " ").replace("-", " ").title()


def validate_slug(slug: str) -> str:
    slug = slug.strip().lower()
    if not SLUG_PATTERN.match(slug):
        raise HTTPException(
            status_code=400,
            detail="Slug must be lowercase letters, numbers, hyphens, or underscores",
        )
    if ".." in slug or "/" in slug or "\\" in slug:
        raise HTTPException(status_code=400, detail="Invalid slug")
    return slug


def _load_name(path: Path, slug: str) -> str:
    meta_path = path / META_FILENAME
    if meta_path.is_file():
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
            if name := data.get("name"):
                return str(name)
        except json.JSONDecodeError:
            pass
    return _slug_display_name(slug)


def _template_info(slug: str) -> TemplateInfo:
    path = template_dir(slug)
    baseline = path / BASELINE_FILENAME
    rules = load_rules(slug)
    return TemplateInfo(
        slug=slug,
        name=_load_name(path, slug),
        baseline_path=str(baseline),
        inbox_path=str(inbox_dir(slug)),
        rules_count=len(rules),
    )


def list_templates() -> list[TemplateInfo]:
    root = templates_root()
    if not root.is_dir():
        return []

    items: list[TemplateInfo] = []
    for path in sorted(root.iterdir()):
        if not path.is_dir():
            continue
        baseline = path / BASELINE_FILENAME
        if not baseline.is_file():
            continue
        slug = path.name
        rules = load_rules(slug)
        items.append(
            TemplateInfo(
                slug=slug,
                name=_load_name(path, slug),
                baseline_path=str(baseline),
                inbox_path=str(inbox_dir(slug)),
                rules_count=len(rules),
            )
        )
    return items


def get_template_or_404(slug: str) -> Path:
    baseline = template_dir(slug) / BASELINE_FILENAME
    if not baseline.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"No baseline PDF at data/templates/{slug}/{BASELINE_FILENAME}",
        )
    return baseline


def load_baseline(slug: str) -> bytes:
    return get_template_or_404(slug).read_bytes()


def baseline_adi_path(slug: str) -> Path:
    return template_dir(slug) / BASELINE_ADI_FILENAME


def load_baseline_adi(slug: str) -> dict[str, Any] | None:
    path = baseline_adi_path(slug)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def save_baseline_adi(slug: str, adi_doc: dict[str, Any]) -> None:
    get_template_or_404(slug)
    baseline_adi_path(slug).write_text(json.dumps(adi_doc, indent=2), encoding="utf-8")


def refresh_baseline_adi(slug: str, pdf_bytes: bytes | None = None) -> dict[str, Any]:
    from app.services.azure.document_intelligence import analyze_pdf, is_configured

    if not is_configured():
        return {}
    content = pdf_bytes if pdf_bytes is not None else load_baseline(slug)
    adi_doc = analyze_pdf(content)
    save_baseline_adi(slug, adi_doc)
    return adi_doc


def load_rules(slug: str) -> list[dict[str, Any]]:
    rules_path = template_dir(slug) / RULES_FILENAME
    if not rules_path.is_file():
        return []
    try:
        data = json.loads(rules_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid rules.json for '{slug}'") from exc
    if isinstance(data, dict) and "rules" in data:
        data = data["rules"]
    if not isinstance(data, list):
        raise HTTPException(status_code=400, detail=f"rules.json for '{slug}' must be a JSON array")
    return [normalize_rule({**rule, "is_active": rule.get("is_active", True)}) for rule in data]


def load_comparison_config(slug: str) -> dict[str, Any]:
    """Strict global defaults — per-template config.json is not used."""
    return ComparisonConfig().model_dump()


def create_template(slug: str, content: bytes, name: str | None = None) -> TemplateInfo:
    slug = validate_slug(slug)
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    folder = template_dir(slug)
    baseline = folder / BASELINE_FILENAME
    if baseline.is_file():
        raise HTTPException(status_code=409, detail=f"Template '{slug}' already exists")

    folder.mkdir(parents=True, exist_ok=True)
    baseline.write_bytes(content)
    inbox_dir(slug).mkdir(parents=True, exist_ok=True)

    display_name = (name or "").strip() or _slug_display_name(slug)
    (folder / META_FILENAME).write_text(json.dumps({"name": display_name}, indent=2), encoding="utf-8")
    (folder / RULES_FILENAME).write_text("[]\n", encoding="utf-8")

    try:
        refresh_baseline_adi(slug, content)
    except Exception:
        pass

    return _template_info(slug)


def update_baseline(slug: str, content: bytes) -> TemplateInfo:
    slug = validate_slug(slug)
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    baseline = get_template_or_404(slug)
    baseline.write_bytes(content)
    try:
        refresh_baseline_adi(slug, content)
    except Exception:
        pass
    return _template_info(slug)


def update_template_name(slug: str, name: str) -> TemplateInfo:
    slug = validate_slug(slug)
    get_template_or_404(slug)

    display_name = name.strip()
    if not display_name:
        raise HTTPException(status_code=400, detail="Display name is required")

    folder = template_dir(slug)
    (folder / META_FILENAME).write_text(json.dumps({"name": display_name}, indent=2), encoding="utf-8")
    return _template_info(slug)


def save_rules(slug: str, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    get_template_or_404(slug)
    rules_path = template_dir(slug) / RULES_FILENAME
    rules_path.write_text(json.dumps(rules, indent=2), encoding="utf-8")
    return rules


def add_rule(slug: str, payload: FieldRuleCreate) -> list[dict[str, Any]]:
    get_template_or_404(slug)
    rules = load_rules(slug)

    field = payload.field.strip().rstrip(":")
    if not field:
        raise HTTPException(status_code=400, detail="Field name is required")

    rule_type = (payload.rule_type or "field").strip().lower()
    if rule_type not in ("field", "zone"):
        raise HTTPException(status_code=400, detail="rule_type must be 'field' or 'zone'")

    if rule_type == "zone" and not payload.bbox:
        raise HTTPException(status_code=400, detail="Zone rules require a bbox [x0, y0, x1, y1]")

    entry: dict[str, Any] = {
        "rule_type": rule_type,
        "field": field,
        "priority": payload.priority,
        "is_active": True,
    }
    if payload.page is not None:
        entry["page"] = payload.page
    if payload.bbox is not None:
        entry["bbox"] = payload.bbox

    rules.append(entry)
    return save_rules(slug, rules)


def delete_rule(slug: str, index: int) -> list[dict[str, Any]]:
    get_template_or_404(slug)
    rules = load_rules(slug)
    if index < 0 or index >= len(rules):
        raise HTTPException(status_code=404, detail="Rule not found")
    rules.pop(index)
    return save_rules(slug, rules)
