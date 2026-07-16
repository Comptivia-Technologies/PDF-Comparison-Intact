export interface InboxFileEntry {
  filename: string
  sha256: string
  size_bytes: number
  status: 'pending' | 'processed'
}

export interface InboxLogLine {
  processed_at: string
  filename: string
  sha256: string
  export_id: string | null
  status: string
  error: string | null
}

export interface InboxStatus {
  slug: string
  year: number
  month: number
  folder_path: string
  pending_count: number
  file_count: number
  files: InboxFileEntry[]
  log: InboxLogLine[]
}

export interface InboxProcessResult {
  inbox_root: string
  year: number
  month: number
  processed_count: number
  skipped_count: number
  error_count: number
  processed: { slug: string; filename: string; export_id: string; passed?: boolean }[]
  skipped: { slug: string; filename: string; reason: string }[]
  errors: { slug: string; filename: string; error: string }[]
}

export interface Template {
  slug: string
  name: string
  baseline_path: string
  inbox_path: string
  rules_count: number
}

export interface FieldRule {
  rule_type: string
  field: string
  priority: number
  is_active?: boolean
  page?: number | null
  bbox?: number[] | null
  ignore_dynamic?: boolean
  required?: boolean
  pattern?: string | null
}

export interface RuleSuggestion {
  field: string
  reason?: string | null
  confidence?: number | null
  page?: number | null
  sample_value?: string | null
  pattern?: string | null
  source: string
}

export interface RuleSuggestResponse {
  source: string
  discovered_count: number
  suggestions: RuleSuggestion[]
}

export interface ExportSummary {
  export_id: string
  slug: string | null
  incoming_filename: string | null
  created_at: string | null
  summary: Record<string, unknown> | null
  passed: boolean | null
}

export interface PageLayout {
  page_number: number
  width: number
  height: number
  unit: string
}

export interface DocumentLayout {
  page_count: number
  pages: PageLayout[]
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
  description: string | null
}

export interface ComparisonResult {
  export_id: string
  slug: string
  incoming_filename: string
  created_at: string | null
  differences: Difference[]
  summary: {
    passed?: boolean
    critical?: number
    warning?: number
    ignored?: number
    required_violations?: number
    pattern_violations?: number
  }
  scores: Record<string, unknown>
  ai_summary: string | null
  evidence: { page: number; filename: string }[]
}
