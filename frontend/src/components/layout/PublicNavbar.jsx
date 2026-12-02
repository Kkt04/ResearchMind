import { useEffect, useState } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { Brain, Menu, X, ArrowRight } from 'lucide-react'

export default function PublicNavbar({ activeSection = 'home' }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()
  const isHome = location.pathname === '/'

  useEffect(() => {
    setMobileOpen(false)
  }, [location.pathname, location.hash])

  const scrollToSection = (sectionId) => {
    setMobileOpen(false)
    if (!isHome) {
      navigate(`/#${sectionId}`)
      return
    }
    if (sectionId === 'home') {
      window.scrollTo({ top: 0, behavior: 'smooth' })
      return
    }
    const el = document.getElementById(sectionId)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  const navLinkClass = (active) =>
    `text-sm font-medium transition-colors px-3 py-1.5 rounded-lg ${
      active
        ? 'text-graph-600 bg-graph-50'
        : 'text-ink/70 hover:text-ink hover:bg-ink/5'
    }`

  return (
    <header className="sticky top-0 z-40 bg-paper/90 backdrop-blur-md border-b border-ink/8">
      <div className="max-w-6xl mx-auto px-4 sm:px-8 h-16 flex items-center justify-between">
        <Link
          to="/"
          onClick={() => isHome && window.scrollTo({ top: 0, behavior: 'smooth' })}
          className="flex items-center gap-2.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-graph-500 rounded-lg"
        >
          <div className="w-8 h-8 rounded-lg bg-graph-500 flex items-center justify-center shadow-sm">
            <Brain size={18} className="text-white" />
          </div>
          <span className="font-display text-lg text-ink tracking-tight">ResearchMind</span>
        </Link>

        <nav className="hidden md:flex items-center gap-1" aria-label="Primary navigation">
          <button
            type="button"
            onClick={() => scrollToSection('home')}
            className={navLinkClass(isHome && activeSection === 'home')}
          >
            Home
          </button>
          <button
            type="button"
            onClick={() => scrollToSection('features')}
            className={navLinkClass(isHome && activeSection === 'features')}
          >
            Features
          </button>
          <NavLink
            to="/how-to-use"
            className={({ isActive }) => navLinkClass(isActive)}
          >
            How to Use
          </NavLink>
          <button
            type="button"
            onClick={() => scrollToSection('about')}
            className={navLinkClass(isHome && activeSection === 'about')}
          >
            About
          </button>
        </nav>

        <div className="hidden md:flex items-center gap-2.5">
          <Link
            to="/workspace"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium bg-ink text-paper hover:bg-ink/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-graph-500"
          >
            Launch ResearchMind <ArrowRight size={15} />
          </Link>
        </div>

        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          className="md:hidden p-2 rounded-lg text-ink/75 hover:bg-ink/5 focus:outline-none focus-visible:ring-2 focus-visible:ring-graph-500"
          aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={mobileOpen}
        >
          {mobileOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
      </div>

      {mobileOpen && (
        <div className="md:hidden border-t border-ink/8 bg-paper px-4 py-4 space-y-1.5">
          <button
            type="button"
            onClick={() => scrollToSection('home')}
            className={`w-full text-left block ${navLinkClass(isHome && activeSection === 'home')}`}
          >
            Home
          </button>
          <button
            type="button"
            onClick={() => scrollToSection('features')}
            className={`w-full text-left block ${navLinkClass(isHome && activeSection === 'features')}`}
          >
            Features
          </button>
          <NavLink
            to="/how-to-use"
            className={({ isActive }) => `block ${navLinkClass(isActive)}`}
          >
            How to Use
          </NavLink>
          <button
            type="button"
            onClick={() => scrollToSection('about')}
            className={`w-full text-left block ${navLinkClass(isHome && activeSection === 'about')}`}
          >
            About
          </button>
          <div className="pt-2 border-t border-ink/8">
            <Link
              to="/workspace"
              className="w-full inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-lg text-sm font-medium bg-graph-500 text-white hover:bg-graph-600 transition-colors"
            >
              Launch ResearchMind <ArrowRight size={15} />
            </Link>
          </div>
        </div>
      )}
    </header>
  )
}
