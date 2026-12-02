import { useState } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { Menu, Brain } from 'lucide-react'
import Sidebar from './components/layout/Sidebar.jsx'
import Landing from './pages/Landing.jsx'
import HowToUse from './pages/HowToUse.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Query from './pages/Query.jsx'
import Review from './pages/Review.jsx'
import NotFound from './pages/NotFound.jsx'

function WorkspaceLayout({ children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false)

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-paper">
      <header className="lg:hidden sticky top-0 z-30 bg-ink text-paper px-4 py-3 flex items-center justify-between border-b border-white/10">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-graph-500 flex items-center justify-center">
            <Brain size={15} className="text-white" />
          </div>
          <span className="font-display text-base tracking-tight">ResearchMind</span>
        </div>
        <button
          onClick={() => setSidebarOpen(true)}
          className="p-1.5 rounded-lg text-white/80 hover:bg-white/10"
          aria-label="Open navigation menu"
        >
          <Menu size={20} />
        </button>
      </header>

      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <main className="flex-1 lg:ml-64 min-w-0">
        {children}
      </main>
    </div>
  )
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/how-to-use" element={<HowToUse />} />
      <Route
        path="/workspace"
        element={(
          <WorkspaceLayout>
            <Dashboard />
          </WorkspaceLayout>
        )}
      />
      <Route path="/library" element={<Navigate to="/workspace" replace />} />
      <Route
        path="/query"
        element={(
          <WorkspaceLayout>
            <Query />
          </WorkspaceLayout>
        )}
      />
      <Route
        path="/review"
        element={(
          <WorkspaceLayout>
            <Review />
          </WorkspaceLayout>
        )}
      />
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}

export default App
