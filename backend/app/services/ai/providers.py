import json
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings


def _get_client() -> AsyncOpenAI | None:
    if not settings.openai_api_key:
        return None
    return AsyncOpenAI(api_key=settings.openai_api_key)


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
