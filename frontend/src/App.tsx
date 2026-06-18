import { BrowserRouter, Navigate, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import ComparePage from './pages/ComparePage'
import TemplatesPage from './pages/TemplatesPage'
import ResultDetailPage, { ResultsListPage } from './pages/ResultsPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Navigate to="/compare" replace />} />
          <Route path="compare" element={<ComparePage />} />
          <Route path="templates" element={<TemplatesPage />} />
          <Route path="results" element={<ResultsListPage />} />
          <Route path="results/:exportId" element={<ResultDetailPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
