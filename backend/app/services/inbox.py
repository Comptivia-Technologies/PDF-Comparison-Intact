from pathlib import Path

from app.core.config import settings


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _resolve_data_path(path_str: str) -> Path:
    raw = Path(path_str)
    if raw.is_absolute():
        return raw
    return (_project_root() / raw).resolve()


def inbox_root() -> Path:
    return _resolve_data_path(settings.watch_inbox_path)


def inbox_path_for_slug(slug: str) -> Path:
    return inbox_root() / slug


def ensure_inbox_folder(slug: str) -> Path:
    path = inbox_path_for_slug(slug)
    path.mkdir(parents=True, exist_ok=True)
    return path


def inbox_path_display(slug: str) -> str:
    return str(inbox_path_for_slug(slug))
