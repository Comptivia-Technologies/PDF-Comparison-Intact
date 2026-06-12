import { useEffect, useState } from 'react'
import { Check, X, Sparkles } from 'lucide-react'
import { api } from '../api/client'
import type { AISuggestion, DocumentType } from '../types'
import { PageHeader, LoadingSpinner, EmptyState } from '../components/UI'

export default function AISuggestionsPage() {
  const [suggestions, setSuggestions] = useState<AISuggestion[]>([])
  const [types, setTypes] = useState<DocumentType[]>([])
  const [filterType, setFilterType] = useState('')
  const [loading, setLoading] = useState(true)

  const load = () => api.getSuggestions(filterType || undefined).then(setSuggestions)

  useEffect(() => {
    Promise.all([load(), api.getDocumentTypes().then(setTypes)]).finally(() => setLoading(false))
  }, [filterType])

  const typeName = (id: string) => types.find((t) => t.id === id)?.name || id

  return (
    <div className="page-shell">
      <PageHeader title="AI Rules" subtitle="Review and approve suggested field rules" />

      <select className="input mb-6 w-auto" value={filterType} onChange={(e) => setFilterType(e.target.value)}>
        <option value="">All document types</option>
        {types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
      </select>

      {loading ? (
        <LoadingSpinner />
      ) : suggestions.length === 0 ? (
        <div className="card">
          <EmptyState icon={Sparkles} title="No pending suggestions" description="AI suggestions appear after comparisons." />
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {suggestions.map((s) => (
            <div key={s.id} className="card-interactive">
              <div className="flex items-center justify-between">
                <span className="badge bg-brand-light text-brand">{Math.round(s.confidence * 100)}% confidence</span>
              </div>
              <h3 className="mt-4 text-lg font-bold text-ink">{s.suggested_rule.label || 'Suggested field'}</h3>
              <p className="mt-1 text-sm text-ink-muted">{typeName(s.document_type_id)}</p>
              <div className="mt-6 flex gap-2">
                <button className="btn-primary flex-1" onClick={async () => { await api.approveSuggestion(s.id); await load() }}>
                  <Check className="h-4 w-4" /> Approve
                </button>
                <button className="btn-secondary flex-1" onClick={async () => { await api.rejectSuggestion(s.id); await load() }}>
                  <X className="h-4 w-4" /> Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
