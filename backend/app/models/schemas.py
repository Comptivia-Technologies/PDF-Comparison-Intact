from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class RuleType(str, Enum):
    LABEL_PROXIMITY = "label_proximity"
    REGEX = "regex"
    BBOX = "bbox"
    AI_PROMOTED = "ai_promoted"


class RuleAction(str, Enum):
    IGNORE = "ignore"


class DiffSeverity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"
    IGNORED = "ignored"


class DiffClassification(str, Enum):
    UNEXPECTED = "unexpected"
    EXPECTED_DYNAMIC = "expected_dynamic"
    NEEDS_REVIEW = "needs_review"


class AIProvider(str, Enum):
    OPENAI = "openai"


class SuggestionStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class AIConfig(BaseModel):
    provider: AIProvider = AIProvider.OPENAI
    model: str = "gpt-4o-mini"
    confidence_threshold: float = 0.85
    temperature: float = 0.0


class ComparisonConfig(BaseModel):
    layers: list[str] = Field(default_factory=lambda: ["text", "layout", "visual", "structural"])
    ignore_case: bool = True
    ignore_whitespace: bool = True
    semantic_match: bool = True
    position_tolerance_pct: float = 2.0
    font_size_tolerance_pt: float = 1.0
    ssim_threshold: float = 0.95
    compare_signatures: bool = True
    compare_page_background: bool = True
    phash_max_distance: int = 12


class OCRConfig(BaseModel):
    enabled: bool = True
    languages: list[str] = Field(default_factory=lambda: ["eng"])
    preprocess: list[str] = Field(default_factory=lambda: ["deskew", "denoise"])


class DocumentTypeCreate(BaseModel):
    name: str
    slug: str
    description: str = ""
    comparison: ComparisonConfig = Field(default_factory=ComparisonConfig)
    ocr: OCRConfig = Field(default_factory=OCRConfig)
    ai: AIConfig = Field(default_factory=AIConfig)


class DocumentTypeUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    comparison: ComparisonConfig | None = None
    ocr: OCRConfig | None = None
    ai: AIConfig | None = None


class DocumentTypeResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str
    comparison: ComparisonConfig
    ocr: OCRConfig
    ai: AIConfig
    template_id: str | None = None
    inbox_path: str | None = None
    created_at: datetime
    updated_at: datetime


class FieldRuleCreate(BaseModel):
    rule_type: RuleType
    pattern: str = ""
    label: str | None = None
    page: int | None = None
    region: list[float] | None = None
    scope: str = "value_fields"
    action: RuleAction = RuleAction.IGNORE
    priority: int = 10


class FieldRuleResponse(BaseModel):
    id: str
    document_type_id: str
    rule_type: RuleType
    pattern: str
    label: str | None = None
    page: int | None = None
    region: list[float] | None = None
    scope: str
    action: RuleAction
    priority: int
    version: int
    source: str
    is_active: bool
    created_at: datetime


class TemplateResponse(BaseModel):
    id: str
    document_type_id: str
    filename: str
    version: int
    is_active: bool
    page_count: int
    gridfs_file_id: str
    created_at: datetime


class JobCreate(BaseModel):
    document_type_id: str
    triggered_by: str = "ui"


class JobResponse(BaseModel):
    id: str
    document_type_id: str
    document_type_name: str | None = None
    template_id: str | None = None
    status: JobStatus
    stages: list[dict[str, Any]] = Field(default_factory=list)
    incoming_filename: str | None = None
    summary: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class DifferenceItem(BaseModel):
    difference_id: str
    layer: str
    severity: DiffSeverity
    classification: DiffClassification
    page: int
    bbox: list[float] | None = None
    reference_value: str | None = None
    incoming_value: str | None = None
    matched_rule: dict[str, Any] | None = None
    description: str | None = None


class ComparisonResultResponse(BaseModel):
    id: str
    job_id: str
    differences: list[DifferenceItem]
    summary: dict[str, Any]
    scores: dict[str, Any]
    ai_summary: str | None = None


class AISuggestionResponse(BaseModel):
    id: str
    document_type_id: str
    suggested_rule: dict[str, Any]
    confidence: float
    provider: str
    status: SuggestionStatus
    created_at: datetime


class DashboardStats(BaseModel):
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    pending_jobs: int
    critical_diffs_today: int
    document_types: int
    pass_rate: float


class AuditLogEntry(BaseModel):
    id: str
    actor: str
    action: str
    entity: str
    entity_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
