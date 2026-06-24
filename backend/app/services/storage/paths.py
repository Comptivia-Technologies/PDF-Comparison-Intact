from pathlib import Path

from app.core.config import settings

BASELINE_FILENAME = "baseline.pdf"
BASELINE_ADI_FILENAME = "baseline_adi.json"
RULES_FILENAME = "rules.json"
META_FILENAME = "meta.json"
PROCESSED_SUFFIX = ".processed"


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


def ensure_data_dirs() -> None:
    templates_root().mkdir(parents=True, exist_ok=True)
    inbox_root().mkdir(parents=True, exist_ok=True)
    exports_root().mkdir(parents=True, exist_ok=True)


def sync_inbox_folders() -> None:
    root = templates_root()
    if not root.is_dir():
        return
    for path in root.iterdir():
        if path.is_dir() and (path / BASELINE_FILENAME).is_file():
            inbox_dir(path.name).mkdir(parents=True, exist_ok=True)
