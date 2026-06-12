import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import ComparePage from './pages/ComparePage'
import ResultDetailPage, { ResultsListPage } from './pages/ResultsPage'
import DocumentTypesPage from './pages/DocumentTypesPage'
import AISuggestionsPage from './pages/AISuggestionsPage'
import ReportsPage from './pages/ReportsPage'
import AuditPage from './pages/AuditPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="compare" element={<ComparePage />} />
          <Route path="results" element={<ResultsListPage />} />
          <Route path="results/:jobId" element={<ResultDetailPage />} />
          <Route path="document-types" element={<DocumentTypesPage />} />
          <Route path="ai-suggestions" element={<AISuggestionsPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="audit" element={<AuditPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
