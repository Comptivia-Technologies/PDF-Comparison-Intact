import { useEffect, useRef, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Upload, CheckCircle2, ArrowRight, FolderOpen } from 'lucide-react'
import { api } from '../api/client'
import type { Template } from '../types'
import { PageHeader, LoadingSpinner, EmptyState } from '../components/UI'

export default function ComparePage() {
  const [templates, setTemplates] = useState<Template[]>([])
  const [selectedSlug, setSelectedSlug] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  useEffect(() => {
    api.getTemplates().then((t) => {
      setTemplates(t)
      if (t.length) setSelectedSlug(t[0].slug)
    }).finally(() => setLoading(false))
  }, [])

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const f = e.dataTransfer.files[0]
    if (f?.type === 'application/pdf') setFile(f)
  }

  const handleCompare = async () => {
    if (!file || !selectedSlug) return
    setSubmitting(true)
    setError('')
    try {
      const result = await api.compare(selectedSlug, file)
      navigate(`/results/${result.export_id}`)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Comparison failed')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return <div className="page-shell"><LoadingSpinner /></div>

  const selected = templates.find((t) => t.slug === selectedSlug)

  return (
    <div className="page-shell">
      <PageHeader title="Compare" subtitle="Upload a PDF against a baseline template from data/templates/" />

      {templates.length === 0 ? (
        <div className="card mx-auto max-w-lg">
          <EmptyState
            icon={FolderOpen}
            title="No templates found"
            description="Add a template under Templates, or place baseline.pdf in data/templates/{slug}/"
            action={<Link to="/templates" className="btn-primary">Add template</Link>}
          />
        </div>
      ) : (
        <div className="mx-auto max-w-2xl space-y-5">
          <div className="card">
            <label className="label">Template</label>
            <select className="input" value={selectedSlug} onChange={(e) => setSelectedSlug(e.target.value)}>
              {templates.map((t) => (
                <option key={t.slug} value={t.slug}>{t.name}</option>
              ))}
            </select>
            {selected && (
              <p className="mt-2 text-xs text-ink-faint">
                Baseline: {selected.baseline_path} · Inbox: {selected.inbox_path} · {selected.rules_count} rule(s)
              </p>
            )}
          </div>

          <div
            className={`relative cursor-pointer overflow-hidden rounded-2xl border-2 border-dashed transition-all ${
              dragging ? 'border-brand bg-brand-light' : file ? 'border-emerald-300 bg-emerald-50/50' : 'border-surface-border bg-white hover:border-brand/40'
            }`}
            onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            onClick={() => inputRef.current?.click()}
          >
            <input ref={inputRef} type="file" accept=".pdf" className="hidden" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            <div className="flex flex-col items-center px-6 py-14">
              {file ? (
                <>
                  <CheckCircle2 className="h-10 w-10 text-emerald-600" />
                  <p className="mt-4 font-bold text-ink">{file.name}</p>
                </>
              ) : (
                <>
                  <Upload className="h-10 w-10 text-ink-faint" />
                  <p className="mt-4 font-bold text-ink">Drop incoming PDF</p>
                  <p className="text-sm text-ink-muted">or click to browse</p>
                </>
              )}
            </div>
          </div>

          {error && <div className="rounded-xl border border-brand/20 bg-brand-light px-4 py-3 text-sm text-brand">{error}</div>}

          <button className="btn-primary w-full py-3.5" disabled={!file || !selectedSlug || submitting} onClick={handleCompare}>
            {submitting ? 'Comparing…' : 'Run comparison'}
            {!submitting && <ArrowRight className="h-4 w-4" />}
          </button>
        </div>
      )}
    </div>
  )
}
