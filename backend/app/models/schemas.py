from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DiffSeverity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"
    IGNORED = "ignored"


class DiffClassification(str, Enum):
    UNEXPECTED = "unexpected"
    EXPECTED_DYNAMIC = "expected_dynamic"
    NEEDS_REVIEW = "needs_review"
    MISSING_REQUIRED = "missing_required"
    PATTERN_MISMATCH = "pattern_mismatch"


class ComparisonConfig(BaseModel):
    layers: list[str] = Field(default_factory=lambda: ["text", "layout", "visual", "structural"])
    ignore_case: bool = False
    ignore_whitespace: bool = False
    position_tolerance_pct: float = 0.5
    ssim_threshold: float = 0.99
    phash_max_distance: int = 4
    compare_page_background: bool = True
    compare_watermark_band: bool = True
    watermark_band_y_start_pct: float = 0.25
    watermark_band_y_end_pct: float = 0.75
    page_render_zoom: float = 1.25
    region_render_zoom: float = 1.5


class RuleType(str, Enum):
    FIELD = "field"
    ZONE = "zone"


class FieldRuleCreate(BaseModel):
    field: str
    priority: int = 10
    rule_type: str = "field"
    page: int | None = None
    bbox: list[float] | None = None
    ignore_dynamic: bool = True
    required: bool = False
    pattern: str | None = None


class FieldRule(BaseModel):
    rule_type: str = "field"
    field: str
    priority: int = 10
    is_active: bool = True
    page: int | None = None
    bbox: list[float] | None = None
    ignore_dynamic: bool = True
    required: bool = False
    pattern: str | None = None


class RuleSuggestion(BaseModel):
    field: str
    reason: str | None = None
    confidence: float | None = None
    page: int | None = None
    sample_value: str | None = None
    pattern: str | None = None
    source: str = "heuristic"


class RuleSuggestResponse(BaseModel):
    source: str
    discovered_count: int
    suggestions: list[RuleSuggestion]


class TemplateInfo(BaseModel):
    slug: str
    name: str
    baseline_path: str
    inbox_path: str
    rules_count: int = 0


class TemplateNameUpdate(BaseModel):
    name: str


class ExportSummary(BaseModel):
    export_id: str
    slug: str | None = None
    incoming_filename: str | None = None
    created_at: str | None = None
    summary: dict[str, Any] | None = None
    passed: bool | None = None


class ComparisonResult(BaseModel):
    export_id: str
    slug: str
    incoming_filename: str
    created_at: str | None = None
    differences: list[dict[str, Any]]
    summary: dict[str, Any]
    scores: dict[str, Any]
    ai_summary: str | None = None
    evidence: list[dict[str, Any]] = Field(default_factory=list)


class InboxProcessResult(BaseModel):
    inbox_root: str
    processed_count: int
    error_count: int
    processed: list[dict[str, Any]]
    errors: list[dict[str, Any]]
