import { useEffect, useRef, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { Upload, CheckCircle2, ArrowRight, FolderOpen, FileText, X } from 'lucide-react'
import { api } from '../api/client'
import type { Template } from '../types'
import { PageHeader, LoadingSpinner, EmptyState } from '../components/UI'

export default function ComparePage() {
  const [templates, setTemplates] = useState<Template[]>([])
  const [selectedSlug, setSelectedSlug] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [showPreview, setShowPreview] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [progress, setProgress] = useState(0)
  const [progressPhase, setProgressPhase] = useState<'upload' | 'processing'>('upload')
  const [error, setError] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  useEffect(() => {
    api.getTemplates().then((t) => {
      setTemplates(t)
      if (t.length) setSelectedSlug(t[0].slug)
    }).finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null)
      setShowPreview(false)
      return
    }
    setShowPreview(false)
    const url = URL.createObjectURL(file)
    setPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const setPdfFile = (f: File | null) => {
    if (f && f.type !== 'application/pdf') return
    setFile(f)
    setError('')
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const f = e.dataTransfer.files[0]
    if (f?.type === 'application/pdf') setPdfFile(f)
  }

  const clearFile = (e: React.MouseEvent) => {
    e.stopPropagation()
    setFile(null)
    setShowPreview(false)
    if (inputRef.current) inputRef.current.value = ''
  }

  const handleCompare = async () => {
    if (!file || !selectedSlug) return
    setShowPreview(false)
    setSubmitting(true)
    setError('')
    setProgress(0)
    setProgressPhase('upload')
    try {
      const result = await api.compareWithProgress(selectedSlug, file, (pct, phase) => {
        setProgress(pct)
        setProgressPhase(phase)
      })
      navigate(`/results/${result.export_id}`)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Comparison failed')
    } finally {
      setSubmitting(false)
      setProgress(0)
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
        <div className="mx-auto max-w-3xl space-y-5">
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
            onClick={() => !file && inputRef.current?.click()}
          >
            <input ref={inputRef} type="file" accept=".pdf" className="hidden" onChange={(e) => setPdfFile(e.target.files?.[0] || null)} />
            <div className="flex flex-col items-center px-6 py-10">
              {file ? (
                <>
                  <div className="flex w-full items-center justify-between">
                    <div className="flex items-center gap-3">
                      <CheckCircle2 className="h-8 w-8 text-emerald-600" />
                      <div>
                        <p className="font-bold text-ink">{file.name}</p>
                        <p className="text-xs text-ink-muted">{(file.size / 1024).toFixed(1)} KB</p>
                      </div>
                    </div>
                    <button type="button" className="btn-ghost p-2" onClick={clearFile} aria-label="Remove file">
                      <X className="h-5 w-5" />
                    </button>
                  </div>
                  {!submitting && (
                    <button
                      type="button"
                      className="btn-secondary mt-4 w-full justify-center py-2 text-sm"
                      onClick={(e) => {
                        e.stopPropagation()
                        setShowPreview((v) => !v)
                      }}
                    >
                      <FileText className="h-4 w-4" />
                      {showPreview ? 'Hide PDF preview' : 'Preview uploaded PDF'}
                    </button>
                  )}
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

          {file && showPreview && previewUrl && !submitting && (
            <div className="card p-0 overflow-hidden">
              <div className="flex items-center gap-2 border-b border-surface-border px-4 py-3">
                <FileText className="h-4 w-4 text-brand" />
                <span className="text-sm font-semibold">Uploaded PDF</span>
              </div>
              <iframe
                src={previewUrl}
                title="PDF preview"
                className="h-[480px] w-full border-0 bg-neutral-100"
              />
            </div>
          )}

          {submitting && (
            <div className="card">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium text-ink">
                  {progressPhase === 'upload' ? 'Uploading PDF…' : 'Running comparison…'}
                </span>
                <span className="text-ink-muted">{progress}%</span>
              </div>
              <div className="mt-2 h-2 overflow-hidden rounded-full bg-canvas-dark">
                <div
                  className="h-full rounded-full bg-brand transition-all duration-300"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          {error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

          <button className="btn-primary w-full py-3.5" disabled={!file || !selectedSlug || submitting} onClick={handleCompare}>
            {submitting ? 'Comparing…' : 'Run comparison'}
            {!submitting && <ArrowRight className="h-4 w-4" />}
          </button>
        </div>
      )}
    </div>
  )
}
