import json
import logging
from typing import Any

from azure.identity import get_bearer_token_provider
from fastapi import HTTPException
from openai import AsyncAzureOpenAI, AsyncOpenAI

from app.core.config import settings
from app.services.azure.credentials import COGNITIVE_SERVICES_SCOPE, entra_configured, get_azure_credential, uses_entra_auth
from app.services.rules.engine import infer_pattern_from_sample

logger = logging.getLogger(__name__)

_client: AsyncAzureOpenAI | AsyncOpenAI | None = None


def ai_configured() -> bool:
    if settings.azure_openai_endpoint.strip() and settings.azure_openai_deployment.strip():
        return uses_entra_auth() and entra_configured()
    return bool(settings.openai_api_key.strip())


def _chat_deployment() -> str:
    if settings.azure_openai_deployment.strip():
        return settings.azure_openai_deployment.strip()
    return settings.openai_model


def _get_client() -> AsyncAzureOpenAI | AsyncOpenAI | None:
    global _client
    if _client is not None:
        return _client

    endpoint = settings.azure_openai_endpoint.strip()
    deployment = settings.azure_openai_deployment.strip()
    if endpoint and deployment:
        if not uses_entra_auth() or not entra_configured():
            logger.warning("Azure OpenAI endpoint set but Entra ID is not configured")
            return None
        try:
            token_provider = get_bearer_token_provider(
                get_azure_credential(),
                COGNITIVE_SERVICES_SCOPE,
            )
            _client = AsyncAzureOpenAI(
                azure_endpoint=endpoint.rstrip("/"),
                api_version=settings.azure_openai_api_version.strip() or "2024-08-01-preview",
                azure_ad_token_provider=token_provider,
            )
            return _client
        except Exception as exc:
            logger.warning("Failed to initialize Azure OpenAI client: %s", exc)
            return None

    if settings.openai_api_key.strip():
        _client = AsyncOpenAI(api_key=settings.openai_api_key.strip())
        return _client

    return None


def _suggestion_pattern(item: dict[str, Any], candidate: dict[str, Any]) -> str | None:
    raw = item.get("pattern")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return infer_pattern_from_sample(candidate.get("sample_value"), candidate["field"])


def _enrich_suggestion(item: dict[str, Any], candidate_map: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    field = str(item.get("field", "")).strip().rstrip(":")
    if not field:
        return None
    base = candidate_map.get(field.lower())
    if not base:
        return None
    confidence = item.get("confidence")
    if confidence is not None:
        try:
            confidence = max(0.0, min(1.0, float(confidence)))
        except (TypeError, ValueError):
            confidence = None
    pattern = _suggestion_pattern(item, base)
    return {
        "field": base["field"],
        "reason": item.get("reason") or "Likely dynamic field",
        "confidence": confidence,
        "page": base.get("page"),
        "sample_value": base.get("sample_value"),
        "pattern": pattern,
        "source": "ai",
    }


async def suggest_field_rules(
    template_name: str,
    candidates: list[dict[str, Any]],
    existing_fields: list[str],
) -> tuple[list[dict[str, Any]], str]:
    if not candidates:
        return [], "none"

    candidate_map = {c["field"].lower(): c for c in candidates}
    client = _get_client()
    if not client:
        raise HTTPException(
            status_code=503,
            detail=(
                "Azure OpenAI is required for rule suggestions. "
                "Set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_DEPLOYMENT."
            ),
        )

    system = (
        "You suggest dynamic field ignore rules for a PDF template comparison system. "
        "Dynamic fields change on every submission (names, IDs, dates, amounts, addresses). "
        "Do NOT suggest static boilerplate (terms, legal notices, fixed headers). "
        "When a candidate has sample_value, suggest a Python regex pattern (fullmatch) that "
        "describes valid incoming values. Use anchors ^ and $. "
        "Return ONLY valid JSON: "
        '{"suggestions":[{"field":"...","reason":"...","confidence":0.0,"pattern":"^...$"}]} '
        "Use only field names from the candidates list. confidence is 0.0 to 1.0. "
        "pattern is optional but recommended when sample_value is present."
    )
    payload = {
        "template": template_name,
        "existing_rules": existing_fields,
        "candidates": candidates[:50],
    }

    try:
        response = await client.chat.completions.create(
            model=_chat_deployment(),
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload)},
            ],
            temperature=0,
            response_format={"type": "json_object"},
        )
        raw = response.choices[0].message.content or "{}"
        data = json.loads(raw)
        suggestions: list[dict[str, Any]] = []
        for item in data.get("suggestions", []):
            enriched = _enrich_suggestion(item, candidate_map)
            if enriched:
                suggestions.append(enriched)
        if suggestions:
            suggestions.sort(key=lambda s: (-(s.get("confidence") or 0), s["field"]))
        return suggestions, "ai"
    except (json.JSONDecodeError, KeyError, TypeError, Exception) as exc:
        logger.warning("AI rule suggestion failed: %s", exc)
        raise HTTPException(status_code=502, detail="AI rule suggestion failed") from exc


async def generate_comparison_summary(differences: list[dict[str, Any]]) -> str:
    critical = [d for d in differences if d.get("severity") == "critical"]
    ignored = [d for d in differences if d.get("severity") == "ignored"]

    if not critical and not ignored:
        return "Documents match. No unexpected differences detected."

    fallback = (
        f"Comparison found {len(critical)} unexpected difference(s). {len(ignored)} dynamic field change(s) were ignored."
        if critical
        else f"All {len(ignored)} detected changes are expected dynamic fields."
    )

    client = _get_client()
    if not client:
        return fallback

    system = "Summarize PDF comparison results for a business user in 2-3 sentences. Be concise and professional."
    user = json.dumps(
        {
            "critical_count": len(critical),
            "ignored_dynamic_count": len(ignored),
            "critical_samples": [
                {"page": d.get("page"), "ref": d.get("reference_value"), "inc": d.get("incoming_value")}
                for d in critical[:5]
            ],
        }
    )

    try:
        response = await client.chat.completions.create(
            model=_chat_deployment(),
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0,
        )
        return response.choices[0].message.content or fallback
    except Exception as exc:
        logger.warning("AI comparison summary failed: %s", exc)
        return fallback
