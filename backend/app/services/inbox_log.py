"""Append-only processed.log for inbox month folders."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.services.storage.paths import PROCESSED_LOG_FILENAME

LOG_SEP = "\t"
LOG_FIELDS = ("processed_at", "filename", "sha256", "export_id", "status", "error")


@dataclass(frozen=True)
class InboxLogEntry:
    processed_at: str
    filename: str
    sha256: str
    export_id: str
    status: str
    error: str

    @property
    def is_success(self) -> bool:
        return self.status == "success"


def file_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def log_path(folder: Path) -> Path:
    return folder / PROCESSED_LOG_FILENAME


def read_log(folder: Path) -> list[InboxLogEntry]:
    path = log_path(folder)
    if not path.is_file():
        return []

    entries: list[InboxLogEntry] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(LOG_SEP)
        if len(parts) < 5:
            continue
        processed_at, filename, sha256, export_id, status = parts[:5]
        error = LOG_SEP.join(parts[5:]) if len(parts) > 5 else ""
        entries.append(
            InboxLogEntry(
                processed_at=processed_at,
                filename=filename,
                sha256=sha256,
                export_id=export_id,
                status=status,
                error=error,
            )
        )
    return entries


def successful_keys(entries: list[InboxLogEntry]) -> set[tuple[str, str]]:
    return {(e.filename, e.sha256) for e in entries if e.is_success}


def append_log_entry(
    folder: Path,
    *,
    filename: str,
    sha256: str,
    export_id: str,
    status: str,
    error: str = "",
) -> InboxLogEntry:
    folder.mkdir(parents=True, exist_ok=True)
    path = log_path(folder)
    if not path.is_file():
        path.write_text(
            "# processed_at\tfilename\tsha256\texport_id\tstatus\terror\n",
            encoding="utf-8",
        )

    entry = InboxLogEntry(
        processed_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        filename=filename,
        sha256=sha256,
        export_id=export_id,
        status=status,
        error=error.replace("\n", " ").replace("\t", " ").strip(),
    )
    row = LOG_SEP.join(
        [
            entry.processed_at,
            entry.filename,
            entry.sha256,
            entry.export_id,
            entry.status,
            entry.error,
        ]
    )
    with path.open("a", encoding="utf-8") as handle:
        handle.write(row + "\n")
    return entry
