export interface DocumentType {
  id: string
  name: string
  slug: string
  description: string
  comparison: Record<string, unknown>
  ocr: Record<string, unknown>
  ai: { provider: string; model: string }
  template_id: string | null
  inbox_path: string | null
  created_at: string
  updated_at: string
}

export interface FieldRule {
  id: string
  document_type_id: string
  rule_type: string
  pattern: string
  label: string | null
  page: number | null
  region: number[] | null
  scope: string
  action: string
  priority: number
  version: number
  source: string
  is_active: boolean
  created_at: string
}

export interface Job {
  id: string
  document_type_id: string
  document_type_name: string | null
  template_id: string | null
  status: 'pending' | 'processing' | 'completed' | 'failed'
  stages: { stage: string; status: string; detail: string; timestamp: string }[]
  incoming_filename: string | null
  summary: {
    passed?: boolean
    total_differences?: number
    critical?: number
    warning?: number
    ignored?: number
  } | null
  error: string | null
  created_at: string
  completed_at: string | null
}

export interface Difference {
  difference_id: string
  layer: string
  severity: string
  classification: string
  page: number
  bbox: number[] | null
  reference_value: string | null
  incoming_value: string | null
  matched_rule: Record<string, unknown> | null
  description: string | null
}

export interface ComparisonResult {
  id: string
  job_id: string
  differences: Difference[]
  summary: Record<string, unknown>
  scores: Record<string, unknown>
  ai_summary: string | null
  evidence: { page: number; file_id: string }[]
}

export interface DashboardStats {
  total_jobs: number
  completed_jobs: number
  failed_jobs: number
  pending_jobs: number
  critical_diffs_today: number
  document_types: number
  pass_rate: number
}

export interface AISuggestion {
  id: string
  document_type_id: string
  suggested_rule: { rule_type: string; label: string; action: string }
  confidence: number
  provider: string
  status: string
  created_at: string
}

export interface AuditEntry {
  id: string
  actor: string
  action: string
  entity: string
  entity_id: string | null
  metadata: Record<string, unknown>
  created_at: string
}
