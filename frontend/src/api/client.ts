const BASE = '/api'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, options)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    const detail = err.detail
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail) || 'Request failed')
  }
  return res.json()
}

function compareWithProgress(
  slug: string,
  file: File,
  onProgress?: (pct: number, phase: 'upload' | 'processing') => void,
): Promise<import('../types').ComparisonResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const form = new FormData()
    form.append('file', file)
    const url = `${BASE}/compare?slug=${encodeURIComponent(slug)}`

    xhr.upload.addEventListener('progress', (e) => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded / e.total) * 85), 'upload')
      }
    })

    xhr.addEventListener('load', () => {
      if (onProgress) onProgress(100, 'processing')
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText))
        } catch {
          reject(new Error('Invalid response from server'))
        }
      } else {
        try {
          const err = JSON.parse(xhr.responseText)
          reject(new Error(typeof err.detail === 'string' ? err.detail : 'Comparison failed'))
        } catch {
          reject(new Error(xhr.statusText || 'Comparison failed'))
        }
      }
    })

    xhr.addEventListener('error', () => reject(new Error('Network error during upload')))
    xhr.open('POST', url)
    xhr.send(form)
    if (onProgress) onProgress(5, 'upload')
  })
}

export const api = {
  getTemplates: () => request<import('../types').Template[]>('/templates'),

  createTemplate: (slug: string, name: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    const params = new URLSearchParams({ slug })
    if (name.trim()) params.set('name', name.trim())
    return request<import('../types').Template>(`/templates?${params}`, { method: 'POST', body: form })
  },

  updateBaseline: (slug: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<import('../types').Template>(`/templates/${encodeURIComponent(slug)}/baseline`, {
      method: 'PUT',
      body: form,
    })
  },

  updateTemplateName: (slug: string, name: string) =>
    request<import('../types').Template>(`/templates/${encodeURIComponent(slug)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    }),

  getBaselinePages: (slug: string) =>
    request<{ page_count: number }>(`/templates/${encodeURIComponent(slug)}/baseline/pages`),

  getBaselineLayout: (slug: string) =>
    request<import('../types').DocumentLayout>(`/templates/${encodeURIComponent(slug)}/baseline/layout`),

  getExportPages: (exportId: string) =>
    request<{ page_count: number }>(`/exports/${encodeURIComponent(exportId)}/pages`),

  getExportLayout: (exportId: string) =>
    request<import('../types').DocumentLayout>(`/exports/${encodeURIComponent(exportId)}/layout`),

  baselinePdfUrl: (slug: string, cacheBust?: number) => {
    const params = cacheBust != null ? `?t=${cacheBust}` : ''
    return `${BASE}/templates/${encodeURIComponent(slug)}/baseline/pdf${params}`
  },

  exportPdfUrl: (exportId: string) => `${BASE}/exports/${encodeURIComponent(exportId)}/pdf`,

  getRules: (slug: string) => request<import('../types').FieldRule[]>(`/templates/${slug}/rules`),

  createRule: (slug: string, data: Record<string, unknown>) =>
    request<import('../types').FieldRule[]>(`/templates/${slug}/rules`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),

  deleteRule: (slug: string, index: number) =>
    request<import('../types').FieldRule[]>(`/templates/${slug}/rules/${index}`, { method: 'DELETE' }),

  suggestRules: (slug: string) =>
    request<import('../types').RuleSuggestResponse>(`/templates/${encodeURIComponent(slug)}/rules/suggest`, {
      method: 'POST',
    }),

  compare: (slug: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<import('../types').ComparisonResult>(`/compare?slug=${encodeURIComponent(slug)}`, {
      method: 'POST',
      body: form,
    })
  },

  compareWithProgress,

  getInboxStatus: (slug: string, year: number, month: number) =>
    request<import('../types').InboxStatus>(
      `/templates/${encodeURIComponent(slug)}/inbox?year=${year}&month=${month}`,
    ),

  processInbox: (slug: string, year: number, month: number) =>
    request<import('../types').InboxProcessResult>(
      `/inbox/process?slug=${encodeURIComponent(slug)}&year=${year}&month=${month}`,
      { method: 'POST' },
    ),

  getExports: () => request<import('../types').ExportSummary[]>('/exports'),
  getExport: (exportId: string) => request<import('../types').ComparisonResult>(`/exports/${exportId}`),
}
