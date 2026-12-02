import { useEffect, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { Network, MessageCircleQuestion, FileText, Brain, X, HelpCircle, Home } from 'lucide-react'
import { getHealth } from '../../lib/api.js'

const navItems = [
  { to: '/workspace', label: 'Research Library', icon: Network, end: true },
  { to: '/query', label: 'Ask Research', icon: MessageCircleQuestion },
  { to: '/review', label: 'Generate Review', icon: FileText },
]

export default function Sidebar({ open, onClose }) {
  const [health, setHealth] = useState(null)

  useEffect(() => {
    let active = true
    const check = async () => {
      try {
        const res = await getHealth()
        if (active) setHealth(res.data)
      } catch {
        if (active) setHealth({ status: 'offline', mongodb: 'disconnected' })
      }
    }
    check()
    const timer = setInterval(check, 30000)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 bg-ink/40 backdrop-blur-sm z-40 lg:hidden"
          onClick={onClose}
        />
      )}
      <aside
        className={`w-64 fixed inset-y-0 left-0 z-50 bg-ink text-paper flex flex-col border-r border-white/5 transform transition-transform duration-200 ease-out ${
          open ? 'translate-x-0' : '-translate-x-full'
        } lg:translate-x-0`}
      >
        <div className="px-6 py-6 border-b border-white/5 flex items-start justify-between">
          <Link to="/" onClick={onClose} className="group block">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-graph-500 flex items-center justify-center">
                <Brain size={18} className="text-white" />
              </div>
              <span className="font-display text-lg tracking-tight group-hover:text-graph-100 transition-colors">
                ResearchMind
              </span>
            </div>
            <p className="text-xs text-white/40 mt-2 font-mono">living literature review</p>
          </Link>
          <button
            onClick={onClose}
            className="lg:hidden text-white/50 hover:text-white p-1"
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="flex-1 px-3 py-6 space-y-1">
          {navItems.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={onClose}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors ${
                  isActive
                    ? 'bg-graph-500/20 text-graph-100 font-medium'
                    : 'text-white/60 hover:text-white hover:bg-white/5'
                }`
              }
            >
              <Icon size={17} />
              {label}
            </NavLink>
          ))}

          <div className="pt-4 mt-4 border-t border-white/10 space-y-1">
            <NavLink
              to="/how-to-use"
              onClick={onClose}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-xs transition-colors ${
                  isActive
                    ? 'bg-graph-500/20 text-graph-100 font-medium'
                    : 'text-white/50 hover:text-white hover:bg-white/5'
                }`
              }
            >
              <HelpCircle size={15} />
              How to Use
            </NavLink>
            <Link
              to="/"
              onClick={onClose}
              className="flex items-center gap-3 px-3 py-2 rounded-lg text-xs text-white/50 hover:text-white hover:bg-white/5 transition-colors"
            >
              <Home size={15} />
              Overview / Home
            </Link>
          </div>
        </nav>

        <div className="px-6 py-5 border-t border-white/5 space-y-2.5">
          {health && (
            <div className="flex items-center gap-2 text-[11px] font-mono">
              <span
                className={`w-2 h-2 rounded-full ${
                  health.mongodb === 'connected' ? 'bg-moss-400' : 'bg-rust-400'
                }`}
              />
              <span className="text-white/50">
                MongoDB: {health.mongodb} · {health.llm_provider || 'llm'}
              </span>
            </div>
          )}
          <p className="text-[11px] text-white/30 leading-relaxed">
            Cognee KG + MongoDB<br />
            <span className="font-mono">retrieve · verify · synthesize</span>
          </p>
        </div>
      </aside>
    </>
  )
}
