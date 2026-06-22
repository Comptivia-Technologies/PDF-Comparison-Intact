import { useEffect, useRef, useState } from 'react'
import { Plus, Trash2, Upload, FolderOpen, Tag, FileText, Pencil } from 'lucide-react'
import { api } from '../api/client'
import type { FieldRule, Template } from '../types'
import { PageHeader, LoadingSpinner, EmptyState, ConfirmModal } from '../components/UI'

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
  const [baselinePreviewVersion, setBaselinePreviewVersion] = useState(0)
  const [editingName, setEditingName] = useState(false)
  const [editName, setEditName] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)
  const baselineFileRef = useRef<HTMLInputElement>(null)
  const [confirmModal, setConfirmModal] = useState<{
    title: string
    message: string
    confirmLabel: string
    variant?: 'default' | 'danger'
    onConfirm: () => void | Promise<void>
  } | null>(null)

  const loadTemplates = () => api.getTemplates().then(setTemplates)

  useEffect(() => {
    loadTemplates().finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (selected) {
      api.getRules(selected.slug).then(setRules)
      setEditName(selected.name)
      setEditingName(false)
      setBaselinePreviewVersion((v) => v + 1)
    } else {
      setRules([])
    }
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

  const handleDeleteRule = (index: number) => {
    if (!selected) return
    const rule = rules[index]
    setConfirmModal({
      title: 'Delete rule',
      message: rule ? `Remove the "${rule.field}" field rule?` : 'Delete this rule?',
      confirmLabel: 'Delete',
      variant: 'danger',
      onConfirm: async () => {
        setSaving(true)
        setError('')
        try {
          const updated = await api.deleteRule(selected.slug, index)
          setRules(updated)
          await loadTemplates()
          setSelected((prev) => (prev ? { ...prev, rules_count: updated.length } : prev))
          setConfirmModal(null)
        } catch (e) {
          setError(e instanceof Error ? e.message : 'Failed to delete rule')
        } finally {
          setSaving(false)
        }
      },
    })
  }

  const handleBaselineFileSelected = (file: File) => {
    setConfirmModal({
      title: 'Replace baseline PDF',
      message: `Replace the baseline with "${file.name}"? Future comparisons will use the new file. Field rules are kept.`,
      confirmLabel: 'Replace',
      onConfirm: async () => {
        if (!selected) return
        setSaving(true)
        setError('')
        try {
          const updated = await api.updateBaseline(selected.slug, file)
          await loadTemplates()
          setSelected(updated)
          setBaselinePreviewVersion((v) => v + 1)
          setConfirmModal(null)
        } catch (e) {
          setError(e instanceof Error ? e.message : 'Failed to replace baseline')
        } finally {
          setSaving(false)
          if (baselineFileRef.current) baselineFileRef.current.value = ''
        }
      },
    })
  }

  const closeConfirmModal = () => {
    if (saving) return
    setConfirmModal(null)
    if (baselineFileRef.current) baselineFileRef.current.value = ''
  }

  const handleSaveName = async () => {
    if (!selected || !editName.trim()) return
    setSaving(true)
    setError('')
    try {
      const updated = await api.updateTemplateName(selected.slug, editName.trim())
      await loadTemplates()
      setSelected(updated)
      setEditingName(false)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to update name')
    } finally {
      setSaving(false)
    }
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
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    {editingName ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          className="input max-w-xs"
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                        />
                        <button className="btn-primary" disabled={saving || !editName.trim()} onClick={handleSaveName}>
                          Save
                        </button>
                        <button
                          className="btn-secondary"
                          onClick={() => {
                            setEditingName(false)
                            setEditName(selected.name)
                          }}
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2">
                        <h2 className="text-lg font-bold">{selected.name}</h2>
                        <button
                          className="btn-ghost p-1.5 text-ink-muted"
                          title="Edit display name"
                          onClick={() => setEditingName(true)}
                        >
                          <Pencil className="h-4 w-4" />
                        </button>
                      </div>
                    )}
                    <p className="mt-1 text-sm text-ink-muted">Slug: {selected.slug}</p>
                    <p className="mt-2 text-xs text-ink-faint break-all">Baseline: {selected.baseline_path}</p>
                    <p className="text-xs text-ink-faint break-all">Inbox: {selected.inbox_path}</p>
                  </div>
                </div>

                <div className="mt-5 border-t border-surface-border pt-5">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-brand" />
                    <h3 className="font-bold">Baseline PDF</h3>
                  </div>
                  <div className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-start">
                    <img
                      src={api.baselineThumbnailUrl(selected.slug, 1, baselinePreviewVersion)}
                      alt="Baseline preview"
                      className="max-h-48 rounded-lg border border-surface-border bg-white shadow-soft"
                    />
                    <div className="space-y-3">
                      <p className="text-sm text-ink-muted">
                        Upload a new PDF to replace the baseline. Field rules are kept.
                      </p>
                      <button
                        type="button"
                        className="btn-secondary flex items-center gap-2"
                        disabled={saving}
                        onClick={() => baselineFileRef.current?.click()}
                      >
                        <Upload className="h-4 w-4" />
                        Replace baseline PDF
                      </button>
                      <input
                        ref={baselineFileRef}
                        type="file"
                        accept=".pdf"
                        className="hidden"
                        onChange={(e) => {
                          const file = e.target.files?.[0]
                          if (file) handleBaselineFileSelected(file)
                        }}
                      />
                    </div>
                  </div>
                </div>
              </div>

              <div className="card">
                <div className="flex items-center gap-2">
                  <Tag className="h-4 w-4 text-brand" />
                  <h3 className="font-bold">Dynamic field rules</h3>
                  <span className="badge bg-canvas-dark text-ink-muted">{rules.length}</span>
                </div>
                <p className="mt-2 text-sm text-ink-muted">
                  Ignore changes to the value after each field label. Values stop at the next detected label
                  (colon or double-space). For hard layouts, add a zone rule in rules.json with bbox.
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
                          {r.page != null && (
                            <span className="ml-2 text-xs text-ink-faint">page {r.page}</span>
                          )}
                          {r.bbox && (
                            <span className="ml-2 text-xs text-ink-faint font-mono">
                              [{r.bbox.map((n) => Math.round(n)).join(', ')}]
                            </span>
                          )}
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

      <ConfirmModal
        open={confirmModal !== null}
        title={confirmModal?.title ?? ''}
        message={confirmModal?.message ?? ''}
        confirmLabel={confirmModal?.confirmLabel ?? 'Confirm'}
        variant={confirmModal?.variant}
        loading={saving}
        onConfirm={() => confirmModal?.onConfirm()}
        onCancel={closeConfirmModal}
      />
    </div>
  )
}
