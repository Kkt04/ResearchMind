import { Link } from 'react-router-dom'
import { ArrowLeft, Compass } from 'lucide-react'
import PublicNavbar from '../components/layout/PublicNavbar.jsx'

export default function NotFound() {
  return (
    <div className="min-h-screen bg-paper text-ink flex flex-col">
      <PublicNavbar />
      <main className="flex-1 flex items-center justify-center px-4 py-20">
        <div className="text-center max-w-md">
          <div className="w-12 h-12 rounded-2xl bg-graph-50 text-graph-600 flex items-center justify-center mx-auto mb-4">
            <Compass size={24} />
          </div>
          <p className="text-xs font-mono uppercase text-graph-600 mb-2">404 · Page Not Found</p>
          <h1 className="font-display text-3xl text-ink mb-2">We could not find that route</h1>
          <p className="text-sm text-ink/60 mb-6">
            Return to the ResearchMind overview, open the interactive guide, or jump into your research workspace.
          </p>
          <div className="flex flex-wrap justify-center gap-2.5">
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium bg-white border border-ink/12 text-ink hover:border-graph-300"
            >
              <ArrowLeft size={14} /> Home
            </Link>
            <Link
              to="/workspace"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium bg-graph-500 text-white hover:bg-graph-600"
            >
              Open Workspace
            </Link>
          </div>
        </div>
      </main>
    </div>
  )
}
