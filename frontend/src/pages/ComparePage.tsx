import { useEffect, useRef, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Upload, CheckCircle2, FileText, ArrowRight } from 'lucide-react'
import { api } from '../api/client'
import type { DocumentType } from '../types'
import { PageHeader, LoadingSpinner, EmptyState } from '../components/UI'

export default function ComparePage() {
  const [types, setTypes] = useState<DocumentType[]>([])
  const [selectedType, setSelectedType] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  useEffect(() => {
    api.getDocumentTypes().then((t) => {
      setTypes(t)
      if (t.length) setSelectedType(t[0].id)
    }).finally(() => setLoading(false))
  }, [])

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const f = e.dataTransfer.files[0]
    if (f?.type === 'application/pdf') setFile(f)
  }

  const handleCompare = async () => {
    if (!file || !selectedType) return
    setSubmitting(true)
    setError('')
    try {
      const job = await api.compare(selectedType, file)
      navigate(`/results/${job.id}`)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Comparison failed')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return <div className="page-shell"><LoadingSpinner /></div>

  return (
    <div className="page-shell">
      <PageHeader title="Compare" subtitle="Upload a PDF against its template" />

      {types.length === 0 ? (
        <div className="card mx-auto max-w-lg">
          <EmptyState
            icon={FileText}
            title="No document types"
            description="Create a document type and upload a template first."
            action={<Link to="/document-types" className="btn-primary">Set up types</Link>}
          />
        </div>
      ) : (
        <div className="mx-auto grid max-w-4xl gap-6 lg:grid-cols-5">
          {/* Steps sidebar */}
          <div className="hidden space-y-4 lg:col-span-2 lg:block">
            {[
              { step: '01', title: 'Select type', desc: 'Choose the document category' },
              { step: '02', title: 'Upload PDF', desc: 'Drop or browse your file' },
              { step: '03', title: 'Review', desc: 'See diffs across all layers' },
            ].map((s) => (
              <div key={s.step} className="flex gap-4 rounded-2xl border border-surface-border bg-white p-4 shadow-soft">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-light text-xs font-bold text-brand">
                  {s.step}
                </div>
                <div>
                  <div className="font-semibold text-ink">{s.title}</div>
                  <div className="text-sm text-ink-muted">{s.desc}</div>
                </div>
              </div>
            ))}
          </div>

          {/* Main form */}
          <div className="space-y-5 lg:col-span-3">
            <div className="card">
              <label className="label">Document type</label>
              <select className="input" value={selectedType} onChange={(e) => setSelectedType(e.target.value)}>
                {types.map((t) => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </select>
            </div>

            <div
              className={`relative cursor-pointer overflow-hidden rounded-2xl border-2 border-dashed transition-all duration-200 ${
                dragging
                  ? 'border-brand bg-brand-light shadow-elevated scale-[1.01]'
                  : file
                    ? 'border-emerald-300 bg-emerald-50/50'
                    : 'border-surface-border bg-white hover:border-brand/40 hover:shadow-card'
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
                    <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-100">
                      <CheckCircle2 className="h-7 w-7 text-emerald-600" />
                    </div>
                    <p className="mt-5 text-lg font-bold text-ink">{file.name}</p>
                    <p className="mt-1 text-sm text-ink-muted">{(file.size / 1024).toFixed(0)} KB · Ready</p>
                  </>
                ) : (
                  <>
                    <div className={`flex h-14 w-14 items-center justify-center rounded-2xl transition ${dragging ? 'bg-brand text-white' : 'bg-canvas-dark'}`}>
                      <Upload className={`h-7 w-7 ${dragging ? 'text-white' : 'text-ink-faint'}`} />
                    </div>
                    <p className="mt-5 text-lg font-bold text-ink">Drop PDF here</p>
                    <p className="mt-1 text-sm text-ink-muted">or click to browse</p>
                  </>
                )}
              </div>
            </div>

            {error && (
              <div className="rounded-xl border border-brand/20 bg-brand-light px-4 py-3 text-sm font-medium text-brand">
                {error}
              </div>
            )}

            <button
              className="btn-primary w-full py-3.5 text-base"
              disabled={!file || !selectedType || submitting}
              onClick={handleCompare}
            >
              {submitting ? 'Analyzing…' : 'Run comparison'}
              {!submitting && <ArrowRight className="h-4 w-4" />}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
