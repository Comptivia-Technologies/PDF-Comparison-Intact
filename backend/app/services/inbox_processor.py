from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.services.compare_runner import run_comparison
from app.services.inbox_log import append_log_entry, file_sha256, read_log, successful_keys
from app.services.storage.paths import PDF_SUFFIX, ensure_inbox_month_dir, inbox_month_dir, inbox_root
from app.services.storage.templates import get_template_or_404, list_templates


def _is_inbox_pdf(path: Path) -> bool:
    return path.is_file() and path.name.lower().endswith(PDF_SUFFIX)


def _list_pdfs(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if _is_inbox_pdf(p))


def get_inbox_status(slug: str, year: int, month: int) -> dict[str, Any]:
    get_template_or_404(slug)
    folder = ensure_inbox_month_dir(slug, year, month)
    log_entries = read_log(folder)
    done = successful_keys(log_entries)

    files: list[dict[str, Any]] = []
    pending_count = 0
    for path in _list_pdfs(folder):
        content = path.read_bytes()
        digest = file_sha256(content)
        processed = (path.name, digest) in done
        if not processed:
            pending_count += 1
        files.append(
            {
                "filename": path.name,
                "sha256": digest,
                "size_bytes": len(content),
                "status": "processed" if processed else "pending",
            }
        )

    return {
        "slug": slug,
        "year": year,
        "month": month,
        "folder_path": str(folder),
        "pending_count": pending_count,
        "file_count": len(files),
        "files": files,
        "log": [
            {
                "processed_at": e.processed_at,
                "filename": e.filename,
                "sha256": e.sha256,
                "export_id": e.export_id or None,
                "status": e.status,
                "error": e.error or None,
            }
            for e in reversed(log_entries)
        ],
    }


async def process_inbox(
    slug: str | None = None,
    year: int | None = None,
    month: int | None = None,
    filename: str | None = None,
) -> dict[str, Any]:
    if year is None or month is None:
        raise HTTPException(status_code=400, detail="year and month are required")

    if slug:
        get_template_or_404(slug)
        slugs = [slug]
    else:
        slugs = [t.slug for t in list_templates()]

    if not slugs:
        raise HTTPException(status_code=404, detail="No templates configured")

    processed: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for item_slug in slugs:
        folder = ensure_inbox_month_dir(item_slug, year, month)
        log_entries = read_log(folder)
        done = successful_keys(log_entries)

        paths = _list_pdfs(folder)
        if filename:
            paths = [p for p in paths if p.name == filename]

        for path in paths:
            content = b""
            try:
                content = path.read_bytes()
                if not content:
                    append_log_entry(
                        folder,
                        filename=path.name,
                        sha256=file_sha256(b""),
                        export_id="",
                        status="error",
                        error="Empty file",
                    )
                    errors.append({"slug": item_slug, "filename": path.name, "error": "Empty file"})
                    continue

                digest = file_sha256(content)
                if (path.name, digest) in done:
                    skipped.append({"slug": item_slug, "filename": path.name, "reason": "already processed"})
                    continue

                result = await run_comparison(item_slug, content, path.name)
                export_id = result["export_id"]
                append_log_entry(
                    folder,
                    filename=path.name,
                    sha256=digest,
                    export_id=export_id,
                    status="success",
                )
                done.add((path.name, digest))
                processed.append(
                    {
                        "slug": item_slug,
                        "filename": path.name,
                        "export_id": export_id,
                        "passed": result.get("summary", {}).get("passed"),
                    }
                )
            except Exception as exc:
                digest = file_sha256(content) if content else file_sha256(b"")
                append_log_entry(
                    folder,
                    filename=path.name,
                    sha256=digest,
                    export_id="",
                    status="error",
                    error=str(exc),
                )
                errors.append({"slug": item_slug, "filename": path.name, "error": str(exc)})

    return {
        "inbox_root": str(inbox_root()),
        "year": year,
        "month": month,
        "processed_count": len(processed),
        "skipped_count": len(skipped),
        "error_count": len(errors),
        "processed": processed,
        "skipped": skipped,
        "errors": errors,
    }
