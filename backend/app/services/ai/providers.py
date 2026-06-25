import json
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings
from app.services.rules.engine import infer_pattern_from_sample

DYNAMIC_HINTS = (
    "name", "date", "number", "num", "#", "phone", "email", "address",
    "claim", "policy", "invoice", "account", "birth", "dob", "ssn", "amount",
    "total", "reference", "ref", "customer", "client", "patient", "member", "id",
)

STATIC_HINTS = (
    "terms", "condition", "copyright", "disclaimer", "notice", "rights reserved",
    "confidential", "page ", "continued",
)


def _get_client() -> AsyncOpenAI | None:
    if not settings.openai_api_key:
        return None
    return AsyncOpenAI(api_key=settings.openai_api_key)


def _suggestion_pattern(item: dict[str, Any], candidate: dict[str, Any]) -> str | None:
    raw = item.get("pattern")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return infer_pattern_from_sample(candidate.get("sample_value"), candidate["field"])


def _heuristic_suggest(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for candidate in candidates:
        field = candidate["field"]
        field_lower = field.lower()
        if any(hint in field_lower for hint in STATIC_HINTS):
            continue
        matched = [h for h in DYNAMIC_HINTS if h in field_lower or (h == "#" and "#" in field)]
        if not matched:
            continue
        confidence = min(0.92, 0.55 + len(matched) * 0.12)
        pattern = infer_pattern_from_sample(candidate.get("sample_value"), field)
        reason = f"Label looks like a per-document field ({', '.join(matched[:3])})"
        if pattern:
            reason += f"; suggested pattern from sample"
        results.append(
            {
                "field": field,
                "reason": reason,
                "confidence": round(confidence, 2),
                "page": candidate.get("page"),
                "sample_value": candidate.get("sample_value"),
                "pattern": pattern,
                "source": "heuristic",
            }
        )
    results.sort(key=lambda item: (-item["confidence"], item["field"]))
    return results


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
        return _heuristic_suggest(candidates), "heuristic"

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
            model=settings.openai_model,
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
    except (json.JSONDecodeError, KeyError, TypeError, Exception):
        pass

    return _heuristic_suggest(candidates), "heuristic"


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
            model=settings.openai_model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0,
        )
        return response.choices[0].message.content or fallback
    except Exception:
        return fallback
