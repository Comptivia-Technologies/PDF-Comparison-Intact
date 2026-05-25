from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class RulesConfig(BaseModel):
    ignore_patterns: list[str] = []


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PDFCMP_", case_sensitive=False)

    cors_allow_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
    ]
    # Any localhost / loopback / LAN dev port (e.g. Next.js on 3001 when 3000 is busy).
    cors_allow_origin_regex: str | None = (
        r"https?://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3})(:\d+)?"
    )
    rules_path: Path = Path(__file__).resolve().parents[2] / "config" / "rules.json"

    def load_rules(self) -> RulesConfig:
        raw = json.loads(self.rules_path.read_text(encoding="utf-8"))
        return RulesConfig.model_validate(raw)


settings = Settings()
