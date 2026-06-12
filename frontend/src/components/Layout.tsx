import { useState } from 'react'
import { NavLink, Outlet, Link, useLocation } from 'react-router-dom'
import {
  LayoutDashboard,
  GitCompare,
  ListChecks,
  FolderCog,
  Sparkles,
  FileBarChart,
  Shield,
  Menu,
  X,
  ChevronRight,
} from 'lucide-react'

const nav = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/compare', label: 'Compare', icon: GitCompare },
  { to: '/results', label: 'Results', icon: ListChecks },
  { to: '/document-types', label: 'Document Types', icon: FolderCog },
  { to: '/ai-suggestions', label: 'AI Rules', icon: Sparkles },
  { to: '/reports', label: 'Reports', icon: FileBarChart },
  { to: '/audit', label: 'Audit', icon: Shield },
]

const titles: Record<string, string> = {
  '/': 'Dashboard',
  '/compare': 'Compare',
  '/results': 'Results',
  '/document-types': 'Document Types',
  '/ai-suggestions': 'AI Rules',
  '/reports': 'Reports',
  '/audit': 'Audit',
}

function Logo({ compact }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-3">
      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand shadow-soft">
        <GitCompare className="h-[18px] w-[18px] text-white" strokeWidth={2.5} />
      </div>
      {!compact && (
        <div>
          <div className="text-base font-bold tracking-tight text-ink">DocuCompare</div>
          <div className="text-[10px] font-semibold uppercase tracking-widest text-ink-faint">PDF Intelligence</div>
        </div>
      )}
    </Link>
  )
}

export default function Layout() {
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  const pageTitle = titles[location.pathname] || (location.pathname.startsWith('/results/') ? 'Result' : 'DocuCompare')

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="border-b border-surface-border px-5 py-5">
        <Logo />
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto p-3">
        {nav.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) => `nav-item ${isActive ? 'nav-item-active' : 'hover:bg-canvas'}`}
          >
            <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={2} />
            {label}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-surface-border p-4">
        <Link to="/compare" className="btn-primary w-full" onClick={() => setMobileOpen(false)}>
          New Comparison
        </Link>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-canvas lg:flex">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-surface-border bg-white shadow-sidebar lg:block">
        {sidebar}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-ink/40 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-white shadow-elevated">{sidebar}</aside>
        </div>
      )}

      <div className="flex min-h-screen flex-1 flex-col lg:pl-64">
        {/* Top bar */}
        <header className="sticky top-0 z-20 border-b border-surface-border bg-white/80 backdrop-blur-md">
          <div className="flex h-14 items-center justify-between px-4 sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <button className="btn-ghost p-2 lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Menu">
                {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
              </button>
              <div className="flex items-center gap-2 text-sm">
                <span className="hidden text-ink-faint sm:inline">DocuCompare</span>
                <ChevronRight className="hidden h-3.5 w-3.5 text-ink-faint sm:inline" />
                <span className="font-semibold text-ink">{pageTitle}</span>
              </div>
            </div>
            <Link to="/compare" className="btn-primary hidden text-sm sm:inline-flex lg:hidden">
              Compare
            </Link>
          </div>
        </header>

        <main className="flex-1">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
