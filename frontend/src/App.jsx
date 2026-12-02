import { useState } from 'react'
import { Routes, Route } from 'react-router-dom'
import { Menu, Brain } from 'lucide-react'
import Sidebar from './components/layout/Sidebar.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Query from './pages/Query.jsx'
import Review from './pages/Review.jsx'

function App() {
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
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/query" element={<Query />} />
          <Route path="/review" element={<Review />} />
        </Routes>
      </main>
    </div>
  )
}

export default App
