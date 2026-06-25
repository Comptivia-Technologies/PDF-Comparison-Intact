import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'

interface PageHeaderProps {
  title: string
  subtitle?: string
  action?: ReactNode
}

export function PageHeader({ title, subtitle, action }: PageHeaderProps) {
  return (
    <div className="mb-6 flex flex-col gap-4 sm:mb-8 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-ink-muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  )
}

const statusStyles: Record<string, { badge: string; dot: string }> = {
  completed: { badge: 'bg-emerald-50 text-emerald-700', dot: 'bg-emerald-500' },
  processing: { badge: 'bg-sky-50 text-sky-700', dot: 'bg-sky-500 animate-pulse' },
  pending: { badge: 'bg-amber-50 text-amber-700', dot: 'bg-amber-500' },
  failed: { badge: 'bg-red-50 text-red-700', dot: 'bg-red-500' },
  critical: { badge: 'bg-red-50 text-red-700', dot: 'bg-red-500' },
  warning: { badge: 'bg-amber-50 text-amber-800', dot: 'bg-amber-500' },
  ignored: { badge: 'bg-neutral-100 text-neutral-600', dot: 'bg-neutral-400' },
  info: { badge: 'bg-sky-50 text-sky-700', dot: 'bg-sky-500' },
  needs_review: { badge: 'bg-sky-50 text-sky-800', dot: 'bg-sky-500' },
  missing_required: { badge: 'bg-red-50 text-red-800', dot: 'bg-red-600' },
  pattern_mismatch: { badge: 'bg-orange-50 text-orange-800', dot: 'bg-orange-500' },
}

export function StatusBadge({ status }: { status: string }) {
  const key = status === 'needs_review' ? 'needs_review' : status
  const s = statusStyles[key] || { badge: 'bg-canvas-dark text-ink-muted', dot: 'bg-ink-faint' }
  return (
    <span className={`badge ${s.badge}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {status}
    </span>
  )
}

export function StatCard({
  label,
  value,
  icon: Icon,
  trend,
  accent = 'brand',
}: {
  label: string
  value: string | number
  icon?: LucideIcon
  trend?: string
  accent?: 'brand' | 'emerald' | 'amber' | 'sky'
}) {
  const accents = {
    brand: 'bg-brand-light text-brand',
    emerald: 'bg-emerald-50 text-emerald-600',
    amber: 'bg-amber-50 text-amber-600',
    sky: 'bg-sky-50 text-sky-600',
  }

  return (
    <div className="card group transition-all hover:shadow-elevated">
      <div className="flex items-start justify-between">
        {Icon && (
          <div className={`flex h-10 w-10 items-center justify-center rounded-xl ${accents[accent]} transition group-hover:scale-105`}>
            <Icon className="h-5 w-5" strokeWidth={2} />
          </div>
        )}
        {trend && <span className="text-xs font-medium text-emerald-600">{trend}</span>}
      </div>
      <div className="mt-4 text-sm font-medium text-ink-muted">{label}</div>
      <div className="mt-1 text-3xl font-bold tracking-tight text-ink">{value}</div>
    </div>
  )
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
}: {
  icon: LucideIcon
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-center">
      <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-canvas-dark">
        <Icon className="h-6 w-6 text-ink-faint" />
      </div>
      <h3 className="mt-5 text-lg font-bold text-ink">{title}</h3>
      {description && <p className="mt-2 max-w-sm text-sm text-ink-muted">{description}</p>}
      {action && <div className="mt-6">{action}</div>}
    </div>
  )
}

export function LoadingSpinner() {
  return (
    <div className="flex items-center justify-center py-24">
      <div className="relative h-10 w-10">
        <div className="absolute inset-0 rounded-full border-2 border-canvas-dark" />
        <div className="absolute inset-0 animate-spin rounded-full border-2 border-brand border-t-transparent" />
      </div>
    </div>
  )
}

export function SkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="card space-y-3">
          <div className="skeleton h-10 w-10" />
          <div className="skeleton h-4 w-24" />
          <div className="skeleton h-8 w-16" />
        </div>
      ))}
    </div>
  )
}

export function ConfirmModal({
  open,
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'default',
  loading = false,
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  message: string
  confirmLabel?: string
  cancelLabel?: string
  variant?: 'default' | 'danger'
  loading?: boolean
  onConfirm: () => void
  onCancel: () => void
}) {
  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-sm"
      onClick={loading ? undefined : onCancel}
    >
      <div
        className="card w-full max-w-md shadow-elevated"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-modal-title"
      >
        <h2 id="confirm-modal-title" className="text-lg font-bold">
          {title}
        </h2>
        <p className="mt-2 text-sm text-ink-muted">{message}</p>
        <div className="mt-6 flex gap-3">
          <button className="btn-secondary flex-1" disabled={loading} onClick={onCancel}>
            {cancelLabel}
          </button>
          <button
            className={`flex-1 ${variant === 'danger' ? 'btn-primary' : 'btn-primary'}`}
            disabled={loading}
            onClick={onConfirm}
          >
            {loading ? 'Working…' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
