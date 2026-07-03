from typing import Any

from app.services.ai.providers import suggest_field_rules
from app.services.parsing.adi_parser import load_or_parse_baseline, parse_document
from app.services.rules.engine import discover_field_labels, discover_label_starts, extract_field_value
from app.services.storage.templates import get_template_or_404, load_baseline, load_rules


def collect_label_candidates(parsed: dict[str, Any], existing_rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    existing = {r.get("field", "").lower() for r in existing_rules if r.get("field")}
    candidates: dict[str, dict[str, Any]] = {}

    for page in parsed.get("pages", []):
        page_num = page.get("page_number", 1)
        for block in page.get("blocks", []):
            if block.get("type") != "text":
                continue
            content = block.get("content", "")
            if not content.strip():
                continue
            label_starts = discover_label_starts(content)
            for label in discover_field_labels(content):
                key = label.lower()
                if key in existing or key in candidates:
                    continue
                sample = extract_field_value(content, label, label_starts)
                candidates[key] = {
                    "field": label,
                    "page": page_num,
                    "sample_value": sample,
                    "context": content[:240],
                }

    return list(candidates.values())


async def suggest_rules_for_template(slug: str) -> dict[str, Any]:
    get_template_or_404(slug)
    baseline = load_baseline(slug)
    rules = load_rules(slug)
    parsed = await load_or_parse_baseline(slug, baseline)
    candidates = collect_label_candidates(parsed, rules)
    existing_fields = [r["field"] for r in rules if r.get("field")]

    suggestions, source = await suggest_field_rules(slug, candidates, existing_fields)
    return {
        "source": source,
        "discovered_count": len(candidates),
        "suggestions": suggestions,
    }
