import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Plus, Trash2, Upload, FolderOpen, Pencil, Sparkles, Check, X, FileText, ListTree, Inbox, Play, RefreshCw,
} from 'lucide-react'
import { api } from '../api/client'
import type { FieldRule, InboxStatus, RuleSuggestion, Template } from '../types'
import { PageHeader, LoadingSpinner, EmptyState, ConfirmModal } from '../components/UI'
import { PdfPreviewPanel, PageNavigatorStrip } from '../components/PdfPreviewPanel'

type RulesTab = 'rules' | 'suggestions' | 'inbox'

const MONTHS = [
  { value: 1, label: 'January' },
  { value: 2, label: 'February' },
  { value: 3, label: 'March' },
  { value: 4, label: 'April' },
  { value: 5, label: 'May' },
  { value: 6, label: 'June' },
  { value: 7, label: 'July' },
  { value: 8, label: 'August' },
  { value: 9, label: 'September' },
  { value: 10, label: 'October' },
  { value: 11, label: 'November' },
  { value: 12, label: 'December' },
]

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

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
  const [newIgnoreDynamic, setNewIgnoreDynamic] = useState(true)
  const [newRequired, setNewRequired] = useState(false)
  const [newPattern, setNewPattern] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [baselinePreviewVersion, setBaselinePreviewVersion] = useState(0)
  const [baselinePage, setBaselinePage] = useState(1)
  const [baselinePageCount, setBaselinePageCount] = useState(1)
  const [editingName, setEditingName] = useState(false)
  const [editName, setEditName] = useState('')
  const [rulesTab, setRulesTab] = useState<RulesTab>('rules')
  const fileRef = useRef<HTMLInputElement>(null)
  const baselineFileRef = useRef<HTMLInputElement>(null)
  const [confirmModal, setConfirmModal] = useState<{
    title: string
    message: string
    confirmLabel: string
    variant?: 'default' | 'danger'
    onConfirm: () => void | Promise<void>
  } | null>(null)
  const [suggestions, setSuggestions] = useState<RuleSuggestion[]>([])
  const [suggestSource, setSuggestSource] = useState<string | null>(null)
  const [suggesting, setSuggesting] = useState(false)
  const [dismissedSuggestions, setDismissedSuggestions] = useState<Set<string>>(new Set())
  const [includedSuggestionPatterns, setIncludedSuggestionPatterns] = useState<Set<string>>(new Set())
  const currentYear = new Date().getFullYear()
  const [inboxYear, setInboxYear] = useState(currentYear)
  const [inboxMonth, setInboxMonth] = useState(new Date().getMonth() + 1)
  const [inboxStatus, setInboxStatus] = useState<InboxStatus | null>(null)
  const [inboxLoading, setInboxLoading] = useState(false)
  const [inboxProcessing, setInboxProcessing] = useState(false)
  const [inboxMessage, setInboxMessage] = useState('')

  const loadTemplates = () => api.getTemplates().then(setTemplates)

  const loadInbox = async () => {
    if (!selected) return
    setInboxLoading(true)
    try {
      const status = await api.getInboxStatus(selected.slug, inboxYear, inboxMonth)
      setInboxStatus(status)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load inbox')
    } finally {
      setInboxLoading(false)
    }
  }

  useEffect(() => {
    loadTemplates().finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (selected) {
      api.getRules(selected.slug).then(setRules)
      api.getBaselinePages(selected.slug)
        .then((r) => {
          setBaselinePageCount(Math.max(1, r.page_count))
          setBaselinePage(1)
        })
        .catch(() => {
          setBaselinePageCount(1)
          setBaselinePage(1)
        })
      setEditName(selected.name)
      setEditingName(false)
      setBaselinePreviewVersion((v) => v + 1)
      setSuggestions([])
      setSuggestSource(null)
      setDismissedSuggestions(new Set())
      setIncludedSuggestionPatterns(new Set())
      setRulesTab('rules')
      setInboxMessage('')
    } else {
      setRules([])
    }
  }, [selected])

  useEffect(() => {
    if (!selected) {
      setInboxStatus(null)
      return
    }
    setInboxLoading(true)
    api.getInboxStatus(selected.slug, inboxYear, inboxMonth)
      .then(setInboxStatus)
      .catch((e) => {
        setInboxStatus(null)
        if (rulesTab === 'inbox') {
          setError(e instanceof Error ? e.message : 'Failed to load inbox')
        }
      })
      .finally(() => setInboxLoading(false))
  }, [selected, inboxYear, inboxMonth, rulesTab])

  const baselinePdfUrl = selected
    ? api.baselinePdfUrl(selected.slug, baselinePreviewVersion)
    : ''

  const handleSuggestRules = async () => {
    if (!selected) return
    setSuggesting(true)
    setError('')
    setDismissedSuggestions(new Set())
    setIncludedSuggestionPatterns(new Set())
    setRulesTab('suggestions')
    try {
      const result = await api.suggestRules(selected.slug)
      setSuggestions(result.suggestions)
      setSuggestSource(result.source)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to suggest rules')
    } finally {
      setSuggesting(false)
    }
  }

  const handleProcessInbox = async () => {
    if (!selected) return
    setInboxProcessing(true)
    setInboxMessage('')
    setError('')
    try {
      const result = await api.processInbox(selected.slug, inboxYear, inboxMonth)
      const parts = [
        `${result.processed_count} processed`,
        result.skipped_count ? `${result.skipped_count} skipped` : null,
        result.error_count ? `${result.error_count} failed` : null,
      ].filter(Boolean)
      setInboxMessage(parts.join(', '))
      await loadInbox()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Inbox processing failed')
    } finally {
      setInboxProcessing(false)
    }
  }

  const handleAddSuggestion = async (suggestion: RuleSuggestion) => {
    if (!selected) return
    setSaving(true)
    setError('')
    try {
      const updated = await api.createRule(selected.slug, {
        field: suggestion.field,
        priority: 10,
        page: suggestion.page ?? undefined,
        ...flagsForSuggestion(suggestion),
      })
      setRules(updated)
      setSuggestions((prev) => prev.filter((s) => s.field.toLowerCase() !== suggestion.field.toLowerCase()))
      await loadTemplates()
      setSelected((prev) => (prev ? { ...prev, rules_count: updated.length } : prev))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to add rule')
    } finally {
      setSaving(false)
    }
  }

  const handleAddAllSuggestions = async () => {
    if (!selected) return
    const visible = suggestions.filter((s) => !dismissedSuggestions.has(s.field.toLowerCase()))
    if (!visible.length) return
    setSaving(true)
    setError('')
    try {
      let updated = rules
      for (const suggestion of visible) {
        updated = await api.createRule(selected.slug, {
          field: suggestion.field,
          priority: 10,
          page: suggestion.page ?? undefined,
          ...flagsForSuggestion(suggestion),
        })
      }
      setRules(updated)
      setSuggestions([])
      setSuggestSource(null)
      setRulesTab('rules')
      await loadTemplates()
      setSelected((prev) => (prev ? { ...prev, rules_count: updated.length } : prev))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to add rules')
    } finally {
      setSaving(false)
    }
  }

  const visibleSuggestions = suggestions.filter((s) => !dismissedSuggestions.has(s.field.toLowerCase()))

  const ruleCreateFlags = () => ({
    ignore_dynamic: newIgnoreDynamic,
    required: newRequired,
    ...(newPattern.trim() ? { pattern: newPattern.trim() } : {}),
  })

  const flagsForSuggestion = (suggestion: RuleSuggestion) => {
    const includePattern = includedSuggestionPatterns.has(suggestion.field.toLowerCase())
    return {
      ignore_dynamic: newIgnoreDynamic,
      required: newRequired,
      ...(includePattern && suggestion.pattern ? { pattern: suggestion.pattern } : {}),
    }
  }

  const toggleSuggestionPattern = (field: string) => {
    const key = field.toLowerCase()
    setIncludedSuggestionPatterns((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  const ruleOptionCheckboxes = (
    <div className="flex flex-wrap gap-x-4 gap-y-2">
      <label className="flex cursor-pointer items-center gap-2 text-xs text-ink-muted">
        <input
          type="checkbox"
          className="rounded border-surface-border"
          checked={newIgnoreDynamic}
          onChange={(e) => setNewIgnoreDynamic(e.target.checked)}
        />
        Ignore dynamic values
      </label>
      <label className="flex cursor-pointer items-center gap-2 text-xs text-ink-muted">
        <input
          type="checkbox"
          className="rounded border-surface-border"
          checked={newRequired}
          onChange={(e) => setNewRequired(e.target.checked)}
        />
        Required on incoming
      </label>
    </div>
  )

  const patternInput = (
    <div className="mt-3">
      <label className="label text-xs">Value pattern (regex, optional)</label>
      <input
        className="input py-2 font-mono text-xs"
        placeholder='e.g. ^INV-\d+$ or ^POL-\d+$'
        value={newPattern}
        onChange={(e) => setNewPattern(e.target.value)}
      />
    </div>
  )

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
      const updated = await api.createRule(selected.slug, {
        field: newField.trim(),
        priority: 10,
        ...ruleCreateFlags(),
      })
      setRules(updated)
      setNewField('')
      setNewPattern('')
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
          setBaselinePage(1)
          const pages = await api.getBaselinePages(updated.slug)
          setBaselinePageCount(Math.max(1, pages.page_count))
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
    <div className="flex h-[calc(100vh-3.5rem)] flex-col overflow-hidden">
      <div className="shrink-0 border-b border-surface-border bg-white px-4 py-4 sm:px-6 lg:px-8">
        <PageHeader
          title="Templates"
          subtitle="Manage baseline PDFs and dynamic field rules"
          action={
            <button className="btn-primary" onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" /> New template
            </button>
          }
        />
      </div>

      <div className="flex min-h-0 flex-1">
        {/* Template list */}
        <aside className="flex w-56 shrink-0 flex-col border-r border-surface-border bg-white lg:w-60">
          <div className="border-b border-surface-border px-3 py-2.5">
            <p className="text-xs font-semibold uppercase tracking-wide text-ink-faint">Templates</p>
          </div>
          <div className="flex-1 overflow-y-auto p-2">
            {templates.length === 0 ? (
              <p className="px-2 py-8 text-center text-sm text-ink-muted">No templates yet</p>
            ) : (
              templates.map((t) => (
                <button
                  key={t.slug}
                  type="button"
                  onClick={() => setSelected(t)}
                  className={`mb-0.5 w-full rounded-lg px-3 py-2.5 text-left transition ${
                    selected?.slug === t.slug
                      ? 'bg-brand-light text-brand'
                      : 'text-ink-muted hover:bg-canvas'
                  }`}
                >
                  <div className="truncate text-sm font-medium">{t.name}</div>
                  <div className="truncate text-xs opacity-60">{t.slug} · {t.rules_count} rules</div>
                </button>
              ))
            )}
          </div>
        </aside>

        {/* Main workspace */}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col bg-canvas">
          {!selected ? (
            <div className="flex flex-1 items-center justify-center p-8">
              <EmptyState icon={FolderOpen} title="Select a template" description="Choose a template from the list or create a new one." />
            </div>
          ) : (
            <>
              {/* Template toolbar */}
              <div className="flex shrink-0 flex-wrap items-center gap-3 border-b border-surface-border bg-white px-4 py-3 lg:px-6">
                <FileText className="hidden h-4 w-4 text-brand sm:block" />
                <div className="min-w-0 flex-1">
                  {editingName ? (
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        className="input max-w-[220px] py-2"
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                      />
                      <button className="btn-primary py-2" disabled={saving || !editName.trim()} onClick={handleSaveName}>Save</button>
                      <button className="btn-ghost py-2" onClick={() => { setEditingName(false); setEditName(selected.name) }}>Cancel</button>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2">
                      <h2 className="truncate text-base font-bold text-ink">{selected.name}</h2>
                      <button type="button" className="btn-ghost p-1 text-ink-muted" title="Edit name" onClick={() => setEditingName(true)}>
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <span className="hidden text-xs text-ink-faint sm:inline">· {selected.slug}</span>
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  className="btn-secondary py-2 text-xs"
                  disabled={saving}
                  onClick={() => baselineFileRef.current?.click()}
                >
                  <Upload className="h-3.5 w-3.5" />
                  Replace PDF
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

              {error && (
                <div className="shrink-0 border-b border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 lg:px-6">
                  {error}
                </div>
              )}

              {/* PDF + Rules split */}
              <div className="grid min-h-0 flex-1 lg:grid-cols-[1fr_380px] xl:grid-cols-[1fr_420px]">
                {/* PDF viewer */}
                <div className="flex min-h-0 flex-col overflow-hidden border-r border-surface-border bg-white p-4 lg:p-5">
                  <div className="flex min-h-0 flex-1 flex-col">
                    <PdfPreviewPanel
                      title="Baseline"
                      pdfUrl={baselinePdfUrl}
                      page={baselinePage}
                      pageCount={baselinePageCount}
                      onPageChange={setBaselinePage}
                      fillHeight
                    />
                  </div>
                  <PageNavigatorStrip
                    pageCount={baselinePageCount}
                    currentPage={baselinePage}
                    onSelect={setBaselinePage}
                  />
                </div>

                {/* Rules panel */}
                <div className="flex min-h-0 flex-col bg-white">
                  {/* Tabs */}
                  <div className="flex shrink-0 border-b border-surface-border">
                    <button
                      type="button"
                      onClick={() => setRulesTab('rules')}
                      className={`flex flex-1 items-center justify-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
                        rulesTab === 'rules'
                          ? 'border-brand text-brand'
                          : 'border-transparent text-ink-muted hover:text-ink'
                      }`}
                    >
                      <ListTree className="h-4 w-4" />
                      Rules
                      <span className="rounded-full bg-canvas-dark px-2 py-0.5 text-xs font-medium text-ink-muted">{rules.length}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setRulesTab('suggestions')}
                      className={`flex flex-1 items-center justify-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
                        rulesTab === 'suggestions'
                          ? 'border-brand text-brand'
                          : 'border-transparent text-ink-muted hover:text-ink'
                      }`}
                    >
                      <Sparkles className="h-4 w-4" />
                      AI Suggest
                      {visibleSuggestions.length > 0 && (
                        <span className="rounded-full bg-sky-100 px-2 py-0.5 text-xs font-medium text-sky-700">
                          {visibleSuggestions.length}
                        </span>
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => setRulesTab('inbox')}
                      className={`flex flex-1 items-center justify-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition ${
                        rulesTab === 'inbox'
                          ? 'border-brand text-brand'
                          : 'border-transparent text-ink-muted hover:text-ink'
                      }`}
                    >
                      <Inbox className="h-4 w-4" />
                      Inbox
                      {inboxStatus && inboxStatus.pending_count > 0 && rulesTab !== 'inbox' && (
                        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                          {inboxStatus.pending_count}
                        </span>
                      )}
                    </button>
                  </div>

                  {rulesTab === 'rules' && (
                    <div className="flex min-h-0 flex-1 flex-col">
                      <div className="shrink-0 border-b border-surface-border p-4">
                        <div className="flex gap-2">
                          <input
                            className="input flex-1 py-2"
                            placeholder='Field label, e.g. "Bill To"'
                            value={newField}
                            onChange={(e) => setNewField(e.target.value)}
                            onKeyDown={(e) => { if (e.key === 'Enter' && newField.trim()) handleAddRule() }}
                          />
                          <button
                            className="btn-primary shrink-0 px-4 py-2"
                            disabled={saving || !newField.trim()}
                            onClick={handleAddRule}
                          >
                            Add
                          </button>
                        </div>
                        <div className="mt-3">{ruleOptionCheckboxes}</div>
                        {patternInput}
                        <button
                          type="button"
                          className="btn-ghost mt-2 w-full justify-center py-2 text-xs text-ink-muted"
                          disabled={suggesting || saving}
                          onClick={handleSuggestRules}
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          {suggesting ? 'Analyzing baseline…' : 'Suggest rules with AI instead'}
                        </button>
                      </div>

                      <div className="flex-1 overflow-y-auto p-3">
                        {rules.length === 0 ? (
                          <p className="px-2 py-10 text-center text-sm text-ink-faint">
                            No rules yet. Add a field label while viewing the PDF, or use AI Suggest.
                          </p>
                        ) : (
                          <ul className="space-y-1.5">
                            {rules.map((r, i) => (
                              <li
                                key={i}
                                className="group flex items-center gap-2 rounded-lg border border-surface-border px-3 py-2.5 hover:bg-canvas/60"
                              >
                                <div className="min-w-0 flex-1">
                                  <p className="truncate text-sm font-medium text-ink">{r.field}</p>
                                  <p className="text-xs text-ink-faint">
                                    {r.rule_type}
                                    {r.page != null && ` · page ${r.page}`}
                                  </p>
                                  <div className="mt-1 flex flex-wrap gap-1">
                                    {(r.ignore_dynamic ?? true) && (
                                      <span className="rounded bg-neutral-100 px-1.5 py-0.5 text-[10px] font-medium text-neutral-600">
                                        ignore dynamic
                                      </span>
                                    )}
                                    {r.required && (
                                      <span className="rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-medium text-red-700">
                                        required
                                      </span>
                                    )}
                                    {r.pattern && (
                                      <span className="rounded bg-orange-50 px-1.5 py-0.5 text-[10px] font-medium text-orange-700">
                                        pattern
                                      </span>
                                    )}
                                  </div>
                                  {r.pattern && (
                                    <p className="mt-1 truncate font-mono text-[10px] text-ink-faint">{r.pattern}</p>
                                  )}
                                </div>
                                <button
                                  type="button"
                                  className="btn-ghost shrink-0 p-1.5 opacity-0 transition group-hover:opacity-100"
                                  onClick={() => handleDeleteRule(i)}
                                  aria-label="Delete rule"
                                >
                                  <Trash2 className="h-4 w-4 text-red-500" />
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>
                  )}

                  {rulesTab === 'suggestions' && (
                    <div className="flex min-h-0 flex-1 flex-col">
                      <div className="shrink-0 border-b border-surface-border p-4">
                        <button
                          type="button"
                          className="btn-secondary w-full py-2"
                          disabled={suggesting || saving}
                          onClick={handleSuggestRules}
                        >
                          <Sparkles className="h-4 w-4" />
                          {suggesting ? 'Analyzing…' : 'Run AI suggestion'}
                        </button>
                        <div className="mt-3">{ruleOptionCheckboxes}</div>
                        {patternInput}
                        <p className="mt-2 text-xs text-ink-faint">
                          Options apply when adding suggested rules. Check &quot;Include pattern&quot; on a suggestion to save its regex.
                        </p>
                        {visibleSuggestions.length > 0 && (
                          <button
                            type="button"
                            className="btn-primary mt-2 w-full py-2"
                            disabled={saving}
                            onClick={handleAddAllSuggestions}
                          >
                            Add all {visibleSuggestions.length} suggestions
                          </button>
                        )}
                        {suggestSource && !suggesting && (
                          <p className="mt-2 text-center text-xs text-ink-faint">
                            {visibleSuggestions.length === 0
                              ? `No suggestions (${suggestSource === 'ai' ? 'OpenAI' : 'heuristics'})`
                              : `Via ${suggestSource === 'ai' ? 'OpenAI' : 'keyword heuristics'}`}
                          </p>
                        )}
                      </div>

                      <div className="flex-1 overflow-y-auto p-3">
                        {suggesting ? (
                          <div className="flex flex-col items-center justify-center py-16 text-sm text-ink-muted">
                            <Sparkles className="mb-3 h-8 w-8 animate-pulse text-brand" />
                            Scanning baseline for dynamic fields…
                          </div>
                        ) : visibleSuggestions.length === 0 ? (
                          <p className="px-2 py-10 text-center text-sm text-ink-faint">
                            Click &quot;Run AI suggestion&quot; to analyze the baseline PDF and propose field rules.
                          </p>
                        ) : (
                          <ul className="space-y-2">
                            {visibleSuggestions.map((s) => (
                              <li
                                key={s.field}
                                className="rounded-lg border border-surface-border bg-canvas/40 p-3"
                              >
                                <div className="flex items-start justify-between gap-2">
                                  <div className="min-w-0">
                                    <p className="text-sm font-semibold text-ink">{s.field}</p>
                                    <div className="mt-0.5 flex flex-wrap gap-2 text-xs text-ink-faint">
                                      {s.page != null && <span>page {s.page}</span>}
                                      {s.confidence != null && <span>{Math.round(s.confidence * 100)}% match</span>}
                                    </div>
                                  </div>
                                  <div className="flex shrink-0 gap-0.5">
                                    <button
                                      type="button"
                                      className="btn-ghost p-1.5 text-emerald-600"
                                      title="Add rule"
                                      disabled={saving}
                                      onClick={() => handleAddSuggestion(s)}
                                    >
                                      <Check className="h-4 w-4" />
                                    </button>
                                    <button
                                      type="button"
                                      className="btn-ghost p-1.5 text-ink-muted"
                                      title="Dismiss"
                                      onClick={() => setDismissedSuggestions((prev) => new Set(prev).add(s.field.toLowerCase()))}
                                    >
                                      <X className="h-4 w-4" />
                                    </button>
                                  </div>
                                </div>
                                {s.sample_value && (
                                  <p className="mt-2 truncate rounded bg-white px-2 py-1 font-mono text-xs text-ink-muted">
                                    {s.sample_value}
                                  </p>
                                )}
                                {s.pattern && (
                                  <label className="mt-1.5 flex cursor-pointer items-start gap-2 rounded bg-orange-50/60 px-2 py-1.5">
                                    <input
                                      type="checkbox"
                                      className="mt-0.5 rounded border-surface-border"
                                      checked={includedSuggestionPatterns.has(s.field.toLowerCase())}
                                      onChange={() => toggleSuggestionPattern(s.field)}
                                    />
                                    <span className="min-w-0">
                                      <span className="text-xs font-medium text-orange-900">Include pattern</span>
                                      <p className="truncate font-mono text-xs text-orange-800">{s.pattern}</p>
                                    </span>
                                  </label>
                                )}
                                {s.reason && (
                                  <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">{s.reason}</p>
                                )}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>
                  )}

                  {rulesTab === 'inbox' && (
                    <div className="flex min-h-0 flex-1 flex-col">
                      <div className="shrink-0 space-y-3 border-b border-surface-border p-4">
                        <p className="text-xs text-ink-faint">
                          Drop PDFs into the month folder on disk, then process pending files here.
                        </p>
                        <div className="grid grid-cols-2 gap-2">
                          <div>
                            <label className="label">Year</label>
                            <select
                              className="input py-2"
                              value={inboxYear}
                              onChange={(e) => setInboxYear(Number(e.target.value))}
                            >
                              {[currentYear - 1, currentYear, currentYear + 1].map((y) => (
                                <option key={y} value={y}>{y}</option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label className="label">Month</label>
                            <select
                              className="input py-2"
                              value={inboxMonth}
                              onChange={(e) => setInboxMonth(Number(e.target.value))}
                            >
                              {MONTHS.map((m) => (
                                <option key={m.value} value={m.value}>{m.label}</option>
                              ))}
                            </select>
                          </div>
                        </div>
                        {inboxStatus && (
                          <p className="truncate font-mono text-[11px] text-ink-faint">{inboxStatus.folder_path}</p>
                        )}
                        <div className="flex gap-2">
                          <button
                            type="button"
                            className="btn-primary flex-1 py-2"
                            disabled={inboxProcessing || inboxLoading || !inboxStatus?.pending_count}
                            onClick={handleProcessInbox}
                          >
                            <Play className="h-4 w-4" />
                            {inboxProcessing ? 'Processing…' : `Process pending (${inboxStatus?.pending_count ?? 0})`}
                          </button>
                          <button
                            type="button"
                            className="btn-secondary px-3 py-2"
                            disabled={inboxLoading || inboxProcessing}
                            onClick={loadInbox}
                            title="Refresh"
                          >
                            <RefreshCw className={`h-4 w-4 ${inboxLoading ? 'animate-spin' : ''}`} />
                          </button>
                        </div>
                        {inboxMessage && (
                          <p className="text-xs font-medium text-emerald-700">{inboxMessage}</p>
                        )}
                      </div>

                      <div className="flex-1 overflow-y-auto p-3">
                        {inboxLoading && !inboxStatus ? (
                          <div className="flex justify-center py-12"><LoadingSpinner /></div>
                        ) : (
                          <>
                            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-faint">Files</p>
                            {!inboxStatus?.files.length ? (
                              <p className="px-2 py-6 text-center text-sm text-ink-faint">No PDFs in this folder yet.</p>
                            ) : (
                              <ul className="mb-5 space-y-1.5">
                                {inboxStatus.files.map((f) => (
                                  <li
                                    key={`${f.filename}-${f.sha256}`}
                                    className="flex items-center gap-2 rounded-lg border border-surface-border px-3 py-2"
                                  >
                                    <FileText className="h-4 w-4 shrink-0 text-ink-faint" />
                                    <div className="min-w-0 flex-1">
                                      <p className="truncate text-sm font-medium text-ink">{f.filename}</p>
                                      <p className="text-xs text-ink-faint">{formatBytes(f.size_bytes)}</p>
                                    </div>
                                    <span
                                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                                        f.status === 'pending'
                                          ? 'bg-amber-100 text-amber-800'
                                          : 'bg-emerald-100 text-emerald-800'
                                      }`}
                                    >
                                      {f.status}
                                    </span>
                                  </li>
                                ))}
                              </ul>
                            )}

                            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-faint">processed.log</p>
                            {!inboxStatus?.log.length ? (
                              <p className="px-2 py-4 text-center text-sm text-ink-faint">No runs recorded yet.</p>
                            ) : (
                              <ul className="space-y-1.5">
                                {inboxStatus.log.map((entry, i) => (
                                  <li
                                    key={`${entry.processed_at}-${entry.filename}-${i}`}
                                    className="rounded-lg border border-surface-border bg-canvas/40 px-3 py-2 text-xs"
                                  >
                                    <div className="flex items-start justify-between gap-2">
                                      <span className="font-medium text-ink">{entry.filename}</span>
                                      <span
                                        className={`shrink-0 rounded px-1.5 py-0.5 font-semibold uppercase ${
                                          entry.status === 'success'
                                            ? 'bg-emerald-100 text-emerald-800'
                                            : 'bg-red-100 text-red-800'
                                        }`}
                                      >
                                        {entry.status}
                                      </span>
                                    </div>
                                    <p className="mt-1 text-ink-faint">{entry.processed_at}</p>
                                    {entry.export_id && (
                                      <Link
                                        to={`/results/${entry.export_id}`}
                                        className="mt-1 inline-block text-brand hover:underline"
                                      >
                                        View result
                                      </Link>
                                    )}
                                    {entry.error && (
                                      <p className="mt-1 text-red-700">{entry.error}</p>
                                    )}
                                  </li>
                                ))}
                              </ul>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </>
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
                <input className="input" placeholder="insurance_claim_form" value={newSlug} onChange={(e) => setNewSlug(e.target.value.toLowerCase().replace(/\s+/g, '_'))} />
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
              <button className="btn-secondary flex-1" onClick={() => { setShowCreate(false); setError('') }}>Cancel</button>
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
