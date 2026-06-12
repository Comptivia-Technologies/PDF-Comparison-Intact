import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { AuditEntry } from '../types'
import { PageHeader, LoadingSpinner } from '../components/UI'

export default function AuditPage() {
  const [entries, setEntries] = useState<AuditEntry[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.getAuditLog().then(setEntries).finally(() => setLoading(false))
  }, [])

  return (
    <div className="page-shell">
      <PageHeader title="Audit Log" subtitle="System activity trail" />

      {loading ? (
        <LoadingSpinner />
      ) : (
        <div className="table-shell">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-surface-border bg-surface-muted text-left text-xs font-semibold uppercase tracking-wider text-ink-faint">
                  <th className="px-6 py-3">Time</th>
                  <th className="px-6 py-3">Actor</th>
                  <th className="px-6 py-3">Action</th>
                  <th className="px-6 py-3">Entity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-border">
                {entries.map((e) => (
                  <tr key={e.id} className="transition hover:bg-canvas/50">
                    <td className="whitespace-nowrap px-6 py-3.5 text-ink-faint">{new Date(e.created_at).toLocaleString()}</td>
                    <td className="px-6 py-3.5 font-semibold text-ink">{e.actor}</td>
                    <td className="px-6 py-3.5">
                      <span className="badge bg-canvas-dark text-ink-muted">{e.action}</span>
                    </td>
                    <td className="px-6 py-3.5 text-ink-muted">{e.entity}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
