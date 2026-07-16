import { Link } from 'react-router-dom'

export default function HomeFooter() {
  const year = new Date().getFullYear()

  return (
    <footer className="mt-auto border-t border-slate-200/80 bg-white">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-6 py-8 sm:flex-row sm:px-8 lg:px-10">
        <p className="text-sm text-slate-500">
          &copy; {year} DocuCompare. All rights reserved.
        </p>
        <nav className="flex flex-wrap items-center justify-center gap-6 text-sm">
          <Link to="/templates" className="text-slate-500 transition hover:text-slate-900">
            Templates
          </Link>
          <Link to="/results" className="text-slate-500 transition hover:text-slate-900">
            Results
          </Link>
          <span className="cursor-default text-slate-400">Privacy</span>
          <span className="cursor-default text-slate-400">Terms</span>
        </nav>
      </div>
    </footer>
  )
}
