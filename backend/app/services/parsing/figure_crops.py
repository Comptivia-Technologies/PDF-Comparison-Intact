from pathlib import Path
from typing import Any

from app.services.azure.document_intelligence import AnalyzeResponse, get_figure_png_bytes

FIGURES_SUBDIR = "figures"


def figure_crop_filename(figure_id: str) -> str:
    safe_id = figure_id.replace("/", "_").replace("\\", "_")
    return f"{safe_id}.png"


def figure_crop_relative_path(figure_id: str) -> str:
    return f"{FIGURES_SUBDIR}/{figure_crop_filename(figure_id)}"


async def save_figure_crops(
    parsed: dict[str, Any],
    analyze: AnalyzeResponse,
    figures_dir: Path,
) -> dict[str, Any]:
    figures = parsed.get("figures") or []
    if not figures:
        return parsed

    figures_dir.mkdir(parents=True, exist_ok=True)
    for figure in figures:
        figure_id = figure.get("id")
        if not figure_id:
            continue
        png_bytes = await get_figure_png_bytes(
            analyze.model_id,
            analyze.result_id,
            figure_id,
        )
        rel_path = figure_crop_relative_path(figure_id)
        (figures_dir / figure_crop_filename(figure_id)).write_bytes(png_bytes)
        figure["crop_path"] = rel_path

    return parsed


def figures_have_crops(base_dir: Path, parsed: dict[str, Any]) -> bool:
    figures = parsed.get("figures") or []
    if not figures:
        return True
    for figure in figures:
        crop_path = figure.get("crop_path")
        if not crop_path or not (base_dir / crop_path).is_file():
            return False
    return True
