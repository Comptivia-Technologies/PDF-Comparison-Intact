import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from app.services.storage.paths import exports_root


def _safe_filename(name: str) -> str:
    stem = Path(name).stem
    cleaned = re.sub(r"[^\w\-]+", "_", stem).strip("_")
    return cleaned[:80] or "document"


def create_export_id(slug: str, incoming_filename: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    token = uuid4().hex[:8]
    return f"{ts}_{slug}_{_safe_filename(incoming_filename)}_{token}"


def export_dir(export_id: str) -> Path:
    path = exports_root() / export_id
    if not path.is_dir():
        raise HTTPException(status_code=404, detail="Export not found")
    return path


def list_exports(limit: int = 50) -> list[dict[str, Any]]:
    root = exports_root()
    if not root.is_dir():
        return []

    summaries: list[dict[str, Any]] = []
    for path in sorted(root.iterdir(), reverse=True):
        if not path.is_dir():
            continue
        result_file = path / "result.json"
        if not result_file.is_file():
            continue
        try:
            data = json.loads(result_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        summaries.append(
            {
                "export_id": path.name,
                "slug": data.get("slug"),
                "incoming_filename": data.get("incoming_filename"),
                "created_at": data.get("created_at"),
                "summary": data.get("summary"),
                "passed": data.get("summary", {}).get("passed"),
            }
        )
        if len(summaries) >= limit:
            break
    return summaries


def load_export(export_id: str) -> dict[str, Any]:
    result_file = export_dir(export_id) / "result.json"
    if not result_file.is_file():
        raise HTTPException(status_code=404, detail="Export result not found")
    return json.loads(result_file.read_text(encoding="utf-8"))


def save_export(
    export_id: str,
    slug: str,
    incoming_filename: str,
    incoming_bytes: bytes,
    result: dict[str, Any],
) -> Path:
    path = exports_root() / export_id
    path.mkdir(parents=True, exist_ok=True)
    (path / "incoming.pdf").write_bytes(incoming_bytes)
    result["export_id"] = export_id
    result["slug"] = slug
    result["incoming_filename"] = incoming_filename
    result["created_at"] = datetime.now(timezone.utc).isoformat()
    (path / "result.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return path


def export_file_path(export_id: str, filename: str) -> Path:
    path = export_dir(export_id) / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return path
