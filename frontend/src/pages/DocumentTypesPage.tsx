import { useEffect, useState } from 'react'
import { Plus, Trash2, Upload, FolderOpen, Tag } from 'lucide-react'
import { api } from '../api/client'
import type { DocumentType, FieldRule } from '../types'
import { PageHeader, LoadingSpinner, EmptyState } from '../components/UI'

export default function DocumentTypesPage() {
  const [types, setTypes] = useState<DocumentType[]>([])
  const [selected, setSelected] = useState<DocumentType | null>(null)
  const [rules, setRules] = useState<FieldRule[]>([])
  const [loading, setLoading] = useState(true)
  const [showCreate, setShowCreate] = useState(false)
  const [newName, setNewName] = useState('')
  const [newSlug, setNewSlug] = useState('')
  const [newLabel, setNewLabel] = useState('')
  const [newRegex, setNewRegex] = useState('')
  const [templateFile, setTemplateFile] = useState<File | null>(null)

  const load = () => api.getDocumentTypes().then(setTypes)

  useEffect(() => { load().finally(() => setLoading(false)) }, [])
  useEffect(() => { if (selected) api.getRules(selected.id).then(setRules) }, [selected])

  const handleCreate = async () => {
    if (!newName || !newSlug) return
    const t = await api.createDocumentType({ name: newName, slug: newSlug })
    setTypes([...types, t])
    setSelected(t)
    setShowCreate(false)
    setNewName('')
    setNewSlug('')
  }

  if (loading) return <div className="page-shell"><LoadingSpinner /></div>

  return (
    <div className="page-shell !py-0 sm:!py-0 lg:!py-0">
      <div className="px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <PageHeader
          title="Document Types"
          subtitle="Templates, inbox folders, and field rules"
          action={<button className="btn-primary" onClick={() => setShowCreate(true)}><Plus className="h-4 w-4" /> New type</button>}
        />
      </div>

      <div className="flex min-h-[calc(100vh-10rem)] border-t border-surface-border">
        <div className="w-72 shrink-0 border-r border-surface-border bg-white">
          <div className="p-3">
            {types.length === 0 ? (
              <p className="px-3 py-6 text-center text-sm text-ink-muted">No types yet</p>
            ) : types.map((t) => (
              <button
                key={t.id}
                onClick={() => setSelected(t)}
                className={`mb-1 w-full rounded-xl px-4 py-3 text-left transition-all ${
                  selected?.id === t.id
                    ? 'bg-brand-light font-semibold text-brand shadow-soft'
                    : 'text-ink-muted hover:bg-canvas'
                }`}
              >
                <div className="text-sm text-ink">{t.name}</div>
                <div className="mt-0.5 text-xs text-ink-faint">{t.slug}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 bg-canvas p-6 lg:p-8">
          {!selected ? (
            <div className="card">
              <EmptyState icon={Tag} title="Select a document type" description="Choose from the list or create a new one." />
            </div>
          ) : (
            <div className="mx-auto max-w-2xl space-y-5">
              <div className="card">
                <div className="flex items-start justify-between">
                  <div>
                    <h2 className="text-2xl font-bold">{selected.name}</h2>
                    <p className="mt-1 text-sm text-ink-muted">{selected.slug}</p>
                  </div>
                  <button className="btn-ghost text-brand hover:bg-brand-light" onClick={async () => {
                    if (confirm('Delete this document type?')) { await api.deleteDocumentType(selected.id); setSelected(null); await load() }
                  }}><Trash2 className="h-4 w-4" /></button>
                </div>

                {selected.inbox_path && (
                  <div className="mt-6 rounded-xl border border-surface-border bg-surface-muted p-4">
                    <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                      <FolderOpen className="h-4 w-4 text-brand" /> Watch folder
                    </div>
                    <code className="mt-2 block rounded-lg bg-white px-3 py-2 text-xs text-ink-muted ring-1 ring-surface-border">{selected.inbox_path}</code>
                  </div>
                )}

                <div className="mt-6 border-t border-surface-border pt-6">
                  <div className="font-semibold text-ink">Template PDF</div>
                  <p className="mt-1 text-sm text-ink-muted">{selected.template_id ? 'Template configured' : 'No template uploaded'}</p>
                  <div className="mt-4 flex flex-wrap items-center gap-3">
                    <label className="btn-secondary cursor-pointer">
                      Choose file
                      <input type="file" accept=".pdf" className="hidden" onChange={(e) => setTemplateFile(e.target.files?.[0] || null)} />
                    </label>
                    {templateFile && <span className="text-sm text-ink-muted">{templateFile.name}</span>}
                    <button className="btn-primary" disabled={!templateFile} onClick={async () => {
                      if (!templateFile) return
                      await api.uploadTemplate(selected.id, templateFile)
                      await load()
                      setSelected(await api.getDocumentType(selected.id))
                      setTemplateFile(null)
                    }}><Upload className="h-4 w-4" /> Upload</button>
                  </div>
                </div>
              </div>

              <div className="card">
                <h3 className="text-lg font-bold">Field rules</h3>
                <div className="mt-4 space-y-2">
                  {rules.length === 0 && <p className="text-sm text-ink-faint">No rules defined</p>}
                  {rules.map((r) => (
                    <div key={r.id} className="flex items-center justify-between rounded-xl border border-surface-border bg-surface-muted px-4 py-3">
                      <span className="text-sm">
                        <span className="badge bg-brand-light text-brand mr-2">{r.rule_type}</span>
                        {r.label || r.pattern}
                      </span>
                      <button className="text-xs font-semibold text-brand hover:text-brand-dark" onClick={async () => {
                        await api.deleteRule(r.id)
                        setRules(await api.getRules(selected.id))
                      }}>Remove</button>
                    </div>
                  ))}
                </div>
                <div className="mt-6 grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="label">Label proximity</label>
                    <div className="flex gap-2">
                      <input className="input" placeholder="Claim Number" value={newLabel} onChange={(e) => setNewLabel(e.target.value)} />
                      <button className="btn-secondary shrink-0" onClick={async () => {
                        if (!newLabel) return
                        await api.createRule(selected.id, { rule_type: 'label_proximity', label: newLabel, priority: 10 })
                        setRules(await api.getRules(selected.id))
                        setNewLabel('')
                      }}>Add</button>
                    </div>
                  </div>
                  <div>
                    <label className="label">Regex pattern</label>
                    <div className="flex gap-2">
                      <input className="input" placeholder="\d{2}/\d{2}/\d{4}" value={newRegex} onChange={(e) => setNewRegex(e.target.value)} />
                      <button className="btn-secondary shrink-0" onClick={async () => {
                        if (!newRegex) return
                        await api.createRule(selected.id, { rule_type: 'regex', pattern: newRegex, priority: 20 })
                        setRules(await api.getRules(selected.id))
                        setNewRegex('')
                      }}>Add</button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-sm">
          <div className="card w-full max-w-md animate-slide-up shadow-elevated">
            <h2 className="text-xl font-bold">New document type</h2>
            <div className="mt-5 space-y-4">
              <div>
                <label className="label">Name</label>
                <input className="input" value={newName} onChange={(e) => {
                  setNewName(e.target.value)
                  setNewSlug(e.target.value.toLowerCase().replace(/\s+/g, '_').replace(/[^a-z0-9_]/g, ''))
                }} />
              </div>
              <div>
                <label className="label">Slug</label>
                <input className="input" value={newSlug} onChange={(e) => setNewSlug(e.target.value)} />
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => setShowCreate(false)}>Cancel</button>
              <button className="btn-primary" onClick={handleCreate}>Create</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
