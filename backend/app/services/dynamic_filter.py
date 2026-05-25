from __future__ import annotations

import re

from app.core.settings import RulesConfig


class DynamicContentFilter:
    def __init__(self, rules: RulesConfig) -> None:
        self._compiled: list[re.Pattern[str]] = []
        for pattern in rules.ignore_patterns:
            self._compiled.append(re.compile(pattern, flags=re.IGNORECASE | re.MULTILINE))

    def clean_text(self, text: str) -> str:
        cleaned = text
        for rx in self._compiled:
            cleaned = rx.sub("", cleaned)

        # Normalize whitespace to reduce noise across extraction variations
        cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
        cleaned = re.sub(r"[ \t]+", " ", cleaned)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned.strip()

