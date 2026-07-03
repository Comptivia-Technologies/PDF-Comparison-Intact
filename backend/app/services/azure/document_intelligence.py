import asyncio
from dataclasses import dataclass
from typing import Any

from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import (
    AnalyzeDocumentRequest,
    AnalyzeOutputOption,
    AnalyzeResult,
)
from azure.core.credentials import AzureKeyCredential
from fastapi import HTTPException

from app.core.config import settings


@dataclass
class AnalyzeResponse:
    result: AnalyzeResult
    result_id: str
    model_id: str


def _get_client() -> DocumentIntelligenceClient:
    if not settings.azure_di_endpoint or not settings.azure_di_key:
        raise HTTPException(
            status_code=503,
            detail="Azure Document Intelligence is not configured. Set AZURE_DI_ENDPOINT and AZURE_DI_KEY.",
        )
    return DocumentIntelligenceClient(
        endpoint=settings.azure_di_endpoint.rstrip("/"),
        credential=AzureKeyCredential(settings.azure_di_key),
    )


def _analyze_sync(pdf_bytes: bytes) -> AnalyzeResponse:
    client = _get_client()
    poller = client.begin_analyze_document(
        settings.azure_di_model,
        AnalyzeDocumentRequest(bytes_source=pdf_bytes),
        output=[AnalyzeOutputOption.FIGURES],
    )
    result = poller.result()
    result_id = poller.details.get("operation_id") or poller.details.get("id") or ""
    if not result_id:
        raise HTTPException(status_code=502, detail="ADI analyze did not return an operation id")
    model_id = result.model_id or settings.azure_di_model
    return AnalyzeResponse(result=result, result_id=result_id, model_id=model_id)


def _get_figure_png_sync(model_id: str, result_id: str, figure_id: str) -> bytes:
    client = _get_client()
    stream = client.get_analyze_result_figure(
        model_id=model_id,
        result_id=result_id,
        figure_id=figure_id,
    )
    return b"".join(stream)


async def analyze_pdf_document(pdf_bytes: bytes) -> AnalyzeResponse:
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Empty PDF")
    return await asyncio.to_thread(_analyze_sync, pdf_bytes)


async def get_figure_png_bytes(model_id: str, result_id: str, figure_id: str) -> bytes:
    return await asyncio.to_thread(_get_figure_png_sync, model_id, result_id, figure_id)


async def analyze_pdf_bytes(pdf_bytes: bytes) -> AnalyzeResult:
    """Backward-compatible helper returning AnalyzeResult only."""
    return (await analyze_pdf_document(pdf_bytes)).result


def analyze_result_to_dict(result: AnalyzeResult) -> dict[str, Any]:
    """Serialize AnalyzeResult for adi_cache.json (debug/reload)."""
    if hasattr(result, "as_dict"):
        return result.as_dict()
    return result  # type: ignore[return-value]
