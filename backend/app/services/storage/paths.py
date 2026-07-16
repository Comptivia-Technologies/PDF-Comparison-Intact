from datetime import datetime
from pathlib import Path

from fastapi import HTTPException

from app.core.config import settings

BASELINE_FILENAME = "baseline.pdf"
RULES_FILENAME = "rules.json"
META_FILENAME = "meta.json"
PROCESSED_LOG_FILENAME = "processed.log"
PDF_SUFFIX = ".pdf"


def project_root() -> Path:
    return Path(__file__).resolve().parents[4]


def resolve_data_path(path_str: str) -> Path:
    raw = Path(path_str)
    if raw.is_absolute():
        return raw
    return (project_root() / raw).resolve()


def templates_root() -> Path:
    return resolve_data_path(settings.templates_path)


def inbox_root() -> Path:
    return resolve_data_path(settings.inbox_path)


def exports_root() -> Path:
    return resolve_data_path(settings.exports_path)


def template_dir(slug: str) -> Path:
    return templates_root() / slug


def inbox_dir(slug: str) -> Path:
    return inbox_root() / slug


def normalize_year(year: int) -> str:
    if year < 2000 or year > 2100:
        raise HTTPException(status_code=400, detail="Year must be between 2000 and 2100")
    return str(year)


def normalize_month(month: int) -> str:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="Month must be between 1 and 12")
    return f"{month:02d}"


def inbox_month_dir(slug: str, year: int, month: int) -> Path:
    return inbox_dir(slug) / normalize_year(year) / normalize_month(month)


def ensure_inbox_month_dir(slug: str, year: int, month: int) -> Path:
    folder = inbox_month_dir(slug, year, month)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def ensure_inbox_year_dirs(slug: str, year: int) -> None:
    year_dir = inbox_dir(slug) / normalize_year(year)
    year_dir.mkdir(parents=True, exist_ok=True)
    for month in range(1, 13):
        (year_dir / f"{month:02d}").mkdir(parents=True, exist_ok=True)


def ensure_data_dirs() -> None:
    templates_root().mkdir(parents=True, exist_ok=True)
    inbox_root().mkdir(parents=True, exist_ok=True)
    exports_root().mkdir(parents=True, exist_ok=True)


def sync_inbox_folders() -> None:
    root = templates_root()
    if not root.is_dir():
        return
    current_year = datetime.now().year
    for path in root.iterdir():
        if path.is_dir() and (path / BASELINE_FILENAME).is_file():
            ensure_inbox_year_dirs(path.name, current_year)
