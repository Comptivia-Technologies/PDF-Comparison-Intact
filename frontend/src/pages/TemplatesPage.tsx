import { useEffect, useRef, useState } from 'react'
import { Plus, Trash2, Upload, FolderOpen, Tag } from 'lucide-react'
import { api } from '../api/client'
import type { FieldRule, Template } from '../types'
import { PageHeader, LoadingSpinner, EmptyState } from '../components/UI'

export default function TemplatesPage() {
  const [templates, setTemplates] = useState<Template[]>([])
  const [selected, setSelected] = useState<Template | null>(null)
  const [rules, setRules] = useState<FieldRule[]>([])
  const [loading, setLoading] = useState(true)
  const [showCreate, setShowCreate] = useState(false)
  const [newSlug, setNewSlug] = useState('')
  const [newName, setNewName] = useState('')
  const [newFile, setNewFile] = useState<File | null>(null)
  const [newField, setNewField] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)

  const loadTemplates = () => api.getTemplates().then(setTemplates)

  useEffect(() => {
    loadTemplates().finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (selected) api.getRules(selected.slug).then(setRules)
    else setRules([])
  }, [selected])

  const handleCreateTemplate = async () => {
    if (!newSlug.trim() || !newFile) return
    setSaving(true)
    setError('')
    try {
      const t = await api.createTemplate(newSlug.trim(), newName, newFile)
      await loadTemplates()
      setSelected(t)
      setShowCreate(false)
      setNewSlug('')
      setNewName('')
      setNewFile(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create template')
    } finally {
      setSaving(false)
    }
  }

  const handleAddRule = async () => {
    if (!selected) return
    setSaving(true)
    setError('')
    try {
      const updated = await api.createRule(selected.slug, { field: newField.trim(), priority: 10 })
      setRules(updated)
      setNewField('')
      await loadTemplates()
      setSelected((prev) => (prev ? { ...prev, rules_count: updated.length } : prev))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to add rule')
    } finally {
      setSaving(false)
    }
  }

  const handleDeleteRule = async (index: number) => {
    if (!selected || !confirm('Delete this rule?')) return
    const updated = await api.deleteRule(selected.slug, index)
    setRules(updated)
    await loadTemplates()
    setSelected((prev) => (prev ? { ...prev, rules_count: updated.length } : prev))
  }

  if (loading) return <div className="page-shell"><LoadingSpinner /></div>

  return (
    <div className="page-shell !py-0 sm:!py-0 lg:!py-0">
      <div className="px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <PageHeader
          title="Templates"
          subtitle="Baseline PDFs and dynamic field rules saved to data/templates/{slug}/"
          action={
            <button className="btn-primary" onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" /> New template
            </button>
          }
        />
      </div>

      <div className="flex min-h-[calc(100vh-10rem)] border-t border-surface-border">
        <div className="w-72 shrink-0 border-r border-surface-border bg-white">
          <div className="p-3">
            {templates.length === 0 ? (
              <p className="px-3 py-6 text-center text-sm text-ink-muted">No templates yet</p>
            ) : (
              templates.map((t) => (
                <button
                  key={t.slug}
                  onClick={() => setSelected(t)}
                  className={`mb-1 w-full rounded-xl px-4 py-3 text-left transition-all ${
                    selected?.slug === t.slug
                      ? 'bg-brand-light font-semibold text-brand shadow-soft'
                      : 'text-ink-muted hover:bg-canvas'
                  }`}
                >
                  <div className="truncate">{t.name}</div>
                  <div className="text-xs opacity-70">{t.slug}</div>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-6 lg:p-8">
          {!selected ? (
            <EmptyState icon={FolderOpen} title="Select a template" description="Choose a template or create a new one." />
          ) : (
            <div className="mx-auto max-w-2xl space-y-6">
              <div className="card">
                <h2 className="text-lg font-bold">{selected.name}</h2>
                <p className="mt-1 text-sm text-ink-muted">Slug: {selected.slug}</p>
                <p className="mt-2 text-xs text-ink-faint break-all">Baseline: {selected.baseline_path}</p>
                <p className="text-xs text-ink-faint break-all">Inbox: {selected.inbox_path}</p>
              </div>

              <div className="card">
                <div className="flex items-center gap-2">
                  <Tag className="h-4 w-4 text-brand" />
                  <h3 className="font-bold">Dynamic field rules</h3>
                  <span className="badge bg-canvas-dark text-ink-muted">{rules.length}</span>
                </div>
                <p className="mt-2 text-sm text-ink-muted">
                  Ignore changes to the value after each field label (even on the same line as other fields).
                </p>

                {rules.length === 0 ? (
                  <p className="mt-4 text-sm text-ink-faint">No rules yet.</p>
                ) : (
                  <ul className="mt-4 space-y-2">
                    {rules.map((r, i) => (
                      <li key={i} className="flex items-center justify-between rounded-xl border border-surface-border px-4 py-3">
                        <div>
                          <span className="badge bg-brand-light text-brand mr-2">{r.rule_type}</span>
                          <span className="text-sm font-medium">{r.field}</span>
                          <span className="ml-2 text-xs text-ink-faint">priority {r.priority}</span>
                        </div>
                        <button className="btn-ghost p-2 text-brand" onClick={() => handleDeleteRule(i)}>
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}

                <div className="mt-6 space-y-3 border-t border-surface-border pt-6">
                  <label className="label">Add field rule</label>
                  <input
                    className="input"
                    placeholder='Field label, e.g. "Bill To" or "Invoice #"'
                    value={newField}
                    onChange={(e) => setNewField(e.target.value)}
                  />
                  <button
                    className="btn-secondary"
                    disabled={saving || !newField.trim()}
                    onClick={handleAddRule}
                  >
                    Add rule
                  </button>
                </div>
              </div>

              {error && <div className="rounded-xl border border-brand/20 bg-brand-light px-4 py-3 text-sm text-brand">{error}</div>}
            </div>
          )}
        </div>
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-sm">
          <div className="card w-full max-w-md shadow-elevated">
            <h2 className="text-lg font-bold">New template</h2>
            <p className="mt-1 text-sm text-ink-muted">Creates data/templates/{'{slug}'}/ with baseline.pdf</p>
            <div className="mt-5 space-y-4">
              <div>
                <label className="label">Slug</label>
                <input
                  className="input"
                  placeholder="insurance_claim_form"
                  value={newSlug}
                  onChange={(e) => setNewSlug(e.target.value.toLowerCase().replace(/\s+/g, '_'))}
                />
              </div>
              <div>
                <label className="label">Display name (optional)</label>
                <input className="input" placeholder="Insurance Claim Form" value={newName} onChange={(e) => setNewName(e.target.value)} />
              </div>
              <div>
                <label className="label">Baseline PDF</label>
                <button type="button" className="input flex w-full items-center gap-2 text-left" onClick={() => fileRef.current?.click()}>
                  <Upload className="h-4 w-4 shrink-0 text-ink-faint" />
                  <span className="truncate">{newFile?.name || 'Choose file…'}</span>
                </button>
                <input ref={fileRef} type="file" accept=".pdf" className="hidden" onChange={(e) => setNewFile(e.target.files?.[0] || null)} />
              </div>
            </div>
            {error && <p className="mt-3 text-sm text-brand">{error}</p>}
            <div className="mt-6 flex gap-3">
              <button className="btn-primary flex-1" disabled={!newSlug.trim() || !newFile || saving} onClick={handleCreateTemplate}>
                {saving ? 'Saving…' : 'Create'}
              </button>
              <button className="btn-secondary flex-1" onClick={() => { setShowCreate(false); setError('') }}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
