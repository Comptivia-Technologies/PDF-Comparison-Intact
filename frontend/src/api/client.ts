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

  baselineThumbnailUrl: (slug: string, page: number, cacheBust?: number) =>
    `${BASE}/templates/${encodeURIComponent(slug)}/baseline/thumbnail/${page}${cacheBust ? `?t=${cacheBust}` : ''}`,

  getRules: (slug: string) => request<import('../types').FieldRule[]>(`/templates/${slug}/rules`),

  createRule: (slug: string, data: Record<string, unknown>) =>
    request<import('../types').FieldRule[]>(`/templates/${slug}/rules`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),

  deleteRule: (slug: string, index: number) =>
    request<import('../types').FieldRule[]>(`/templates/${slug}/rules/${index}`, { method: 'DELETE' }),

  compare: (slug: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<import('../types').ComparisonResult>(`/compare?slug=${encodeURIComponent(slug)}`, {
      method: 'POST',
      body: form,
    })
  },

  getExports: () => request<import('../types').ExportSummary[]>('/exports'),
  getExport: (exportId: string) => request<import('../types').ComparisonResult>(`/exports/${exportId}`),
  evidenceUrl: (exportId: string, page: number) => `${BASE}/exports/${exportId}/evidence/${page}`,
  thumbnailUrl: (exportId: string, page: number) => `${BASE}/exports/${exportId}/thumbnail/${page}`,
}
