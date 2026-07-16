import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Play, FolderOpen, Plus, ExternalLink, Loader2 } from 'lucide-react'
import { api } from '../api/client'
import type { Template } from '../types'
import { PageHeader, LoadingSpinner, EmptyState } from '../components/UI'

type RowRunState = {
  running: boolean
  progress: number
  phase: 'upload' | 'processing'
  filename?: string
  exportId?: string
  passed?: boolean
  error?: string
}

const idleRow = (): RowRunState => ({
  running: false,
  progress: 0,
  phase: 'upload',
})

export default function ComparePage() {
  const [templates, setTemplates] = useState<Template[]>([])
  const [rowState, setRowState] = useState<Record<string, RowRunState>>({})
  const [loading, setLoading] = useState(true)
  const fileRefs = useRef<Record<string, HTMLInputElement | null>>({})

  useEffect(() => {
    api.getTemplates().then(setTemplates).finally(() => setLoading(false))
  }, [])

  const patchRow = (slug: string, patch: Partial<RowRunState>) => {
    setRowState((prev) => ({
      ...prev,
      [slug]: { ...(prev[slug] ?? idleRow()), ...patch },
    }))
  }

  const runComparison = async (slug: string, file: File) => {
    patchRow(slug, {
      running: true,
      progress: 0,
      phase: 'upload',
      filename: file.name,
      exportId: undefined,
      passed: undefined,
      error: undefined,
    })

    try {
      const result = await api.compareWithProgress(slug, file, (pct, phase) => {
        patchRow(slug, { progress: pct, phase })
      })
      patchRow(slug, {
        running: false,
        progress: 100,
        exportId: result.export_id,
        passed: result.summary?.passed,
      })
    } catch (e) {
      patchRow(slug, {
        running: false,
        progress: 0,
        error: e instanceof Error ? e.message : 'Comparison failed',
      })
    } finally {
      const input = fileRefs.current[slug]
      if (input) input.value = ''
    }
  }

  const handleFileSelected = (slug: string, file: File | undefined) => {
    if (!file || file.type !== 'application/pdf') return
    void runComparison(slug, file)
  }

  if (loading) return <div className="page-shell"><LoadingSpinner /></div>

  const activeRuns = Object.values(rowState).filter((r) => r.running).length

  return (
    <div className="page-shell mx-auto max-w-5xl">
      <PageHeader
        title="Compare"
        subtitle="Pick a PDF per baseline — multiple comparisons can run at the same time."
        action={
          <Link to="/templates" className="btn-secondary">
            <Plus className="h-4 w-4" />
            Manage templates
          </Link>
        }
      />

      {templates.length === 0 ? (
        <div className="card mx-auto max-w-lg">
          <EmptyState
            icon={FolderOpen}
            title="No baselines yet"
            description="Create a template with a baseline PDF to start comparing incoming documents."
            action={<Link to="/templates" className="btn-primary">Add template</Link>}
          />
        </div>
      ) : (
        <div className="table-shell overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-surface-muted text-left text-xs uppercase text-ink-faint">
                <th className="px-5 py-3">Baseline</th>
                <th className="hidden px-5 py-3 sm:table-cell">Slug</th>
                <th className="px-5 py-3">Rules</th>
                <th className="px-5 py-3">Status</th>
                <th className="px-5 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {templates.map((t) => {
                const state = rowState[t.slug] ?? idleRow()
                return (
                  <tr key={t.slug} className="align-middle hover:bg-canvas/40">
                    <td className="px-5 py-3.5">
                      <p className="font-semibold text-ink">{t.name}</p>
                    </td>
                    <td className="hidden px-5 py-3.5 font-mono text-xs text-ink-faint sm:table-cell">
                      {t.slug}
                    </td>
                    <td className="px-5 py-3.5 text-ink-muted">{t.rules_count}</td>
                    <td className="px-5 py-3.5">
                      {state.running ? (
                        <div className="min-w-[140px]">
                          <div className="flex items-center gap-2 text-xs text-ink-muted">
                            <Loader2 className="h-3.5 w-3.5 animate-spin text-brand" />
                            <span className="truncate">
                              {state.phase === 'upload' ? 'Uploading' : 'Comparing'}
                              {state.filename ? ` · ${state.filename}` : ''}
                            </span>
                            <span className="shrink-0">{state.progress}%</span>
                          </div>
                          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-canvas-dark">
                            <div
                              className="h-full rounded-full bg-brand transition-all duration-300"
                              style={{ width: `${state.progress}%` }}
                            />
                          </div>
                        </div>
                      ) : state.exportId ? (
                        <div className="flex flex-wrap items-center gap-2">
                          <span className={`text-xs font-semibold ${state.passed ? 'text-emerald-700' : 'text-amber-700'}`}>
                            {state.passed ? 'Passed' : 'Review needed'}
                          </span>
                          <Link
                            to={`/results/${state.exportId}`}
                            className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline"
                          >
                            View result
                            <ExternalLink className="h-3 w-3" />
                          </Link>
                        </div>
                      ) : state.error ? (
                        <p className="max-w-xs truncate text-xs text-red-600" title={state.error}>
                          {state.error}
                        </p>
                      ) : (
                        <span className="text-xs text-ink-faint">Ready</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <input
                        ref={(el) => { fileRefs.current[t.slug] = el }}
                        type="file"
                        accept=".pdf"
                        className="hidden"
                        onChange={(e) => handleFileSelected(t.slug, e.target.files?.[0])}
                      />
                      <button
                        type="button"
                        className="btn-primary py-2 text-xs"
                        disabled={state.running}
                        onClick={() => fileRefs.current[t.slug]?.click()}
                      >
                        <Play className="h-3.5 w-3.5" />
                        {state.running ? 'Running…' : 'Run comparison'}
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {activeRuns > 0 && (
            <p className="border-t border-surface-border px-5 py-2.5 text-xs text-ink-faint">
              {activeRuns} comparison{activeRuns === 1 ? '' : 's'} in progress — you can start more from other rows.
            </p>
          )}
        </div>
      )}
    </div>
  )
}
