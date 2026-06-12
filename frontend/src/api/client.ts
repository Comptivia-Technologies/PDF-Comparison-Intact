const BASE = '/api'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, options)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || 'Request failed')
  }
  return res.json()
}

export const api = {
  getStats: () => request<import('../types').DashboardStats>('/dashboard/stats'),
  getDocumentTypes: () => request<import('../types').DocumentType[]>('/document-types'),
  getDocumentType: (id: string) => request<import('../types').DocumentType>(`/document-types/${id}`),
  createDocumentType: (data: { name: string; slug: string; description?: string }) =>
    request<import('../types').DocumentType>('/document-types', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteDocumentType: (id: string) =>
    request<{ ok: boolean }>(`/document-types/${id}`, { method: 'DELETE' }),
  getRules: (typeId: string) =>
    request<import('../types').FieldRule[]>(`/document-types/${typeId}/rules`),
  createRule: (typeId: string, data: Record<string, unknown>) =>
    request<import('../types').FieldRule>(`/document-types/${typeId}/rules`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  deleteRule: (ruleId: string) =>
    request<{ ok: boolean }>(`/rules/${ruleId}`, { method: 'DELETE' }),
  uploadTemplate: (typeId: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<{ id: string; filename: string; page_count: number }>(
      `/document-types/${typeId}/template`,
      { method: 'POST', body: form }
    )
  },
  getJobs: () => request<import('../types').Job[]>('/jobs'),
  getJob: (id: string) => request<import('../types').Job>(`/jobs/${id}`),
  getJobResult: (id: string) => request<import('../types').ComparisonResult>(`/jobs/${id}/result`),
  compare: (documentTypeId: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<import('../types').Job>(
      `/jobs/compare?document_type_id=${documentTypeId}&triggered_by=ui`,
      { method: 'POST', body: form }
    )
  },
  getSuggestions: (typeId?: string) =>
    request<import('../types').AISuggestion[]>(
      `/ai-suggestions${typeId ? `?document_type_id=${typeId}` : ''}`
    ),
  approveSuggestion: (id: string) =>
    request<{ ok: boolean }>(`/ai-suggestions/${id}/approve`, { method: 'POST' }),
  rejectSuggestion: (id: string) =>
    request<{ ok: boolean }>(`/ai-suggestions/${id}/reject`, { method: 'POST' }),
  getAuditLog: () => request<import('../types').AuditEntry[]>('/audit-log'),
  fileUrl: (fileId: string) => `${BASE}/files/${fileId}`,
  thumbnailUrl: (jobId: string, page: number) => `${BASE}/jobs/${jobId}/thumbnail/${page}`,
}
