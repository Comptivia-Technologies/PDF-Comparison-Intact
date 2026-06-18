from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.services.compare_runner import run_comparison
from app.services.storage.paths import PROCESSED_SUFFIX, inbox_dir, inbox_root
from app.services.storage.templates import get_template_or_404, list_templates

PENDING_SUFFIX = ".pdf"


def _is_pending_pdf(path: Path) -> bool:
    name = path.name.lower()
    return name.endswith(PENDING_SUFFIX) and not name.endswith(f"{PENDING_SUFFIX}{PROCESSED_SUFFIX}")


def _pending_files(slug: str, filename: str | None = None) -> list[Path]:
    folder = inbox_dir(slug)
    if not folder.is_dir():
        return []
    files = sorted(p for p in folder.iterdir() if p.is_file() and _is_pending_pdf(p))
    if filename:
        files = [p for p in files if p.name == filename]
    return files


async def process_inbox(slug: str | None = None, filename: str | None = None) -> dict[str, Any]:
    if slug:
        get_template_or_404(slug)
        slugs = [slug]
    else:
        slugs = [t.slug for t in list_templates()]

    if not slugs:
        raise HTTPException(status_code=404, detail="No templates configured")

    processed: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for item_slug in slugs:
        for path in _pending_files(item_slug, filename):
            try:
                content = path.read_bytes()
                if not content:
                    errors.append({"slug": item_slug, "filename": path.name, "error": "Empty file"})
                    continue
                result = await run_comparison(item_slug, content, path.name)
                path.rename(path.with_suffix(path.suffix + PROCESSED_SUFFIX))
                processed.append(
                    {
                        "slug": item_slug,
                        "filename": path.name,
                        "export_id": result["export_id"],
                        "passed": result.get("summary", {}).get("passed"),
                    }
                )
            except Exception as exc:
                errors.append({"slug": item_slug, "filename": path.name, "error": str(exc)})

    return {
        "inbox_root": str(inbox_root()),
        "processed_count": len(processed),
        "error_count": len(errors),
        "processed": processed,
        "errors": errors,
    }
