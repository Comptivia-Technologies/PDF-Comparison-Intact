import json
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings


def _get_client() -> AsyncOpenAI:
    if not settings.openai_api_key:
        raise RuntimeError("OpenAI API key not configured")
    return AsyncOpenAI(api_key=settings.openai_api_key)


async def _complete(system: str, user: str, json_mode: bool = True) -> str:
    client = _get_client()
    kwargs: dict[str, Any] = {
        "model": settings.openai_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    response = await client.chat.completions.create(**kwargs)
    return response.choices[0].message.content or "{}"


async def suggest_dynamic_fields(
    pages: list[dict[str, Any]], ai_config: dict[str, Any]
) -> list[dict[str, Any]]:
    sample_blocks = []
    for page in pages[:3]:
        for block in page.get("blocks", [])[:15]:
            if block.get("type") == "text" and block.get("content"):
                sample_blocks.append({"page": page["page_number"], "text": block["content"][:120]})

    if not sample_blocks:
        return []

    system = (
        "You analyze document templates and identify fields that typically contain dynamic "
        "data (names, dates, IDs, amounts). Return JSON: "
        '{"suggestions":[{"label":"...","rule_type":"label_proximity","confidence":0.9,"reason":"..."}]}'
    )
    user = f"Document text blocks:\n{json.dumps(sample_blocks, indent=2)}"

    try:
        raw = await _complete(system, user)
        data = json.loads(raw)
        suggestions = []
        for item in data.get("suggestions", []):
            suggestions.append(
                {
                    "suggested_rule": {
                        "rule_type": "label_proximity",
                        "label": item.get("label", ""),
                        "action": "ignore",
                    },
                    "confidence": float(item.get("confidence", 0.7)),
                    "provider": "openai",
                    "reason": item.get("reason", ""),
                }
            )
        return suggestions
    except Exception:
        return _heuristic_suggestions(sample_blocks)


def _heuristic_suggestions(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    keywords = ["name", "date", "number", "claim", "policy", "amount", "dob", "id", "signature"]
    suggestions = []
    seen = set()
    for block in blocks:
        text = block.get("text", "").lower()
        for kw in keywords:
            if kw in text and text not in seen:
                seen.add(text)
                label = block["text"].rstrip(":").strip()
                suggestions.append(
                    {
                        "suggested_rule": {"rule_type": "label_proximity", "label": label, "action": "ignore"},
                        "confidence": 0.75,
                        "provider": "heuristic",
                        "reason": f"Contains keyword '{kw}'",
                    }
                )
                break
    return suggestions[:10]


async def generate_comparison_summary(
    differences: list[dict[str, Any]], ai_config: dict[str, Any]
) -> str:
    critical = [d for d in differences if d.get("severity") == "critical"]
    ignored = [d for d in differences if d.get("severity") == "ignored"]

    if not critical and not ignored:
        return "Documents match. No unexpected differences detected."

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
        return await _complete(system, user, json_mode=False)
    except Exception:
        if critical:
            return (
                f"Comparison found {len(critical)} unexpected difference(s) requiring review. "
                f"{len(ignored)} dynamic field change(s) were correctly ignored."
            )
        return f"All {len(ignored)} detected changes are expected dynamic fields. Document structure matches template."
