import { useCallback, useEffect, useState } from 'react'
import { Plus, Network, Library, Search, AlertCircle, RefreshCw, Loader2, ChevronLeft, ChevronRight } from 'lucide-react'
import Button from '../components/ui/Button.jsx'
import Card from '../components/ui/Card.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import Spinner from '../components/ui/Spinner.jsx'
import PaperCard from '../components/features/PaperCard.jsx'
import AddPaperModal from '../components/features/AddPaperModal.jsx'
import RateModal from '../components/features/RateModal.jsx'
import PaperDetailModal from '../components/features/PaperDetailModal.jsx'
import { getPapers, getPaperStats, getJob, deletePaper } from '../lib/api.js'

const PAGE_SIZE = 9

export default function Dashboard() {
  const [papers, setPapers] = useState([])
  const [stats, setStats] = useState(null)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [hasNext, setHasNext] = useState(false)
  const [search, setSearch] = useState('')
  const [sourceFilter, setSourceFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showAdd, setShowAdd] = useState(false)
  const [ratingTarget, setRatingTarget] = useState(null)
  const [inspectPaperId, setInspectPaperId] = useState(null)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [activeJobs, setActiveJobs] = useState({})

  const loadLibrary = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = { page, limit: PAGE_SIZE }
      if (search.trim()) params.search = search.trim()
      if (sourceFilter) params.source = sourceFilter
      if (statusFilter) params.status = statusFilter

      const [papersRes, statsRes] = await Promise.all([
        getPapers(params),
        getPaperStats(),
      ])
      const list = papersRes.data.papers || []
      setPapers(list)
      setTotal(papersRes.data.total || 0)
      setHasNext(Boolean(papersRes.data.has_next))
      setStats(statsRes.data)

      // Track any pending/processing jobs on initial load
      const inFlight = {}
      list.forEach((p) => {
        if ((p.status === 'pending' || p.status === 'processing') && p.job_id) {
          inFlight[p.job_id] = { id: p.job_id, paper_id: p.id, title: p.title, status: p.status, progress: 15, stage: 'processing' }
        }
      })
      if (Object.keys(inFlight).length > 0) {
        setActiveJobs((prev) => ({ ...inFlight, ...prev }))
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to connect to the backend API.')
    } finally {
      setLoading(false)
    }
  }, [page, search, sourceFilter, statusFilter])

  useEffect(() => {
    const timer = setTimeout(() => { loadLibrary() }, search ? 250 : 0)
    return () => clearTimeout(timer)
  }, [loadLibrary, search])

  // Poll active background ingestion jobs
  useEffect(() => {
    const jobIds = Object.keys(activeJobs).filter((id) => {
      const st = activeJobs[id]?.status
      return st === 'pending' || st === 'processing'
    })
    if (jobIds.length === 0) return

    const interval = setInterval(async () => {
      let needsRefresh = false
      const updated = { ...activeJobs }
      await Promise.all(
        jobIds.map(async (jid) => {
          try {
            const res = await getJob(jid)
            updated[jid] = { ...updated[jid], ...res.data }
            if (res.data.status === 'completed' || res.data.status === 'failed') {
              needsRefresh = true
            }
          } catch {
            // ignore transient polling error
          }
        })
      )
      setActiveJobs(updated)
      if (needsRefresh) {
        loadLibrary()
      }
    }, 1500)

    return () => clearInterval(interval)
  }, [activeJobs, loadLibrary])

  const handleAdded = (paper) => {
    setPage(1)
    setPapers((prev) => [paper, ...prev.slice(0, PAGE_SIZE - 1)])
    setTotal((t) => t + 1)
    if (paper.job_id && (paper.status === 'pending' || paper.status === 'processing')) {
      setActiveJobs((prev) => ({
        ...prev,
        [paper.job_id]: {
          id: paper.job_id,
          paper_id: paper.id,
          title: paper.title,
          status: 'pending',
          progress: 5,
          stage: 'queued',
        },
      }))
    } else {
      loadLibrary()
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    const id = deleteTarget.id
    setDeleteTarget(null)
    setPapers((prev) => prev.filter((p) => p.id !== id))
    try {
      await deletePaper(id)
      loadLibrary()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to delete paper')
      loadLibrary()
    }
  }

  const handleRated = (id, rating, feedback) => {
    setPapers((prev) => prev.map((p) => (p.id === id ? { ...p, rating, feedback } : p)))
    getPaperStats().then((res) => setStats(res.data)).catch(() => {})
  }

  const inFlightJobs = Object.values(activeJobs).filter(
    (j) => j.status === 'pending' || j.status === 'processing'
  )

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-8 py-8 sm:py-10">
      <header className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 mb-8">
        <div>
          <div className="flex items-center gap-2 text-graph-500 mb-2">
            <Network size={16} />
            <span className="text-xs font-mono font-medium uppercase tracking-wide">Knowledge Graph & Library</span>
          </div>
          <h1 className="font-display text-2xl sm:text-3xl text-ink">Your research memory</h1>
          <p className="text-ink/50 mt-1.5 text-sm">
            {stats?.total_papers ?? total} paper{(stats?.total_papers ?? total) !== 1 ? 's' : ''} stored · MongoDB metadata + Cognee graph
          </p>
        </div>
        <Button onClick={() => setShowAdd(true)} className="self-start">
          <Plus size={16} /> Add paper
        </Button>
      </header>

      {stats && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
          <Card className="p-4">
            <p className="text-[11px] font-mono uppercase text-ink/45">Total Papers</p>
            <p className="font-display text-2xl text-ink mt-1">{stats.total_papers}</p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-mono uppercase text-ink/45">Ready in Library</p>
            <p className="font-display text-2xl text-moss-500 mt-1">{stats.by_status?.ready || 0}</p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-mono uppercase text-ink/45">In Progress</p>
            <p className="font-display text-2xl text-graph-600 mt-1">
              {(stats.by_status?.pending || 0) + (stats.by_status?.processing || 0)}
            </p>
          </Card>
          <Card className="p-4">
            <p className="text-[11px] font-mono uppercase text-ink/45">Avg Credibility</p>
            <p className="font-display text-2xl text-ink mt-1">
              {stats.average_rating != null ? `${stats.average_rating}/5` : '—'}
            </p>
          </Card>
        </div>
      )}

      {inFlightJobs.length > 0 && (
        <div className="mb-6 space-y-2">
          {inFlightJobs.map((job) => (
            <div key={job.id} className="bg-graph-50 border border-graph-100 rounded-xl px-4 py-3">
              <div className="flex items-center justify-between text-xs mb-1.5">
                <div className="flex items-center gap-2 font-medium text-graph-900 truncate">
                  <Loader2 size={13} className="animate-spin text-graph-600 shrink-0" />
                  <span className="truncate">Ingesting: {job.title}</span>
                </div>
                <span className="font-mono text-graph-600 shrink-0 ml-2">
                  {job.stage} · {job.progress || 0}%
                </span>
              </div>
              <div className="w-full h-1.5 bg-graph-100 rounded-full overflow-hidden">
                <div
                  className="h-full bg-graph-500 transition-all duration-300"
                  style={{ width: `${Math.max(8, job.progress || 0)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-col sm:flex-row gap-3 mb-6">
        <div className="relative flex-1">
          <Search size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-ink/35" />
          <input
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1) }}
            placeholder="Search by title, author, methodology, or tag..."
            className="w-full pl-9 pr-4 py-2.5 text-sm bg-white border border-ink/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-graph-400/40"
          />
        </div>
        <select
          value={sourceFilter}
          onChange={(e) => { setSourceFilter(e.target.value); setPage(1) }}
          className="px-3.5 py-2.5 text-sm bg-white border border-ink/10 rounded-xl focus:outline-none"
        >
          <option value="">All sources</option>
          <option value="arxiv">arXiv</option>
          <option value="pdf">PDF</option>
          <option value="url">URL</option>
          <option value="text">Text</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}
          className="px-3.5 py-2.5 text-sm bg-white border border-ink/10 rounded-xl focus:outline-none"
        >
          <option value="">All statuses</option>
          <option value="ready">Ready</option>
          <option value="processing">Processing</option>
          <option value="pending">Pending</option>
          <option value="failed">Failed</option>
        </select>
      </div>

      {error && (
        <div className="mb-6 flex items-center justify-between gap-3 bg-rust-400/10 border border-rust-400/20 text-rust-500 px-4 py-3 rounded-xl text-sm">
          <div className="flex items-center gap-2">
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
          <Button variant="ghost" size="sm" onClick={loadLibrary}>
            <RefreshCw size={13} /> Retry
          </Button>
        </div>
      )}

      {loading ? (
        <div className="flex justify-center py-24"><Spinner size={28} className="text-graph-400" /></div>
      ) : papers.length === 0 ? (
        <EmptyState
          icon={Library}
          title={search || sourceFilter || statusFilter ? 'No matching papers' : 'No papers yet'}
          description={
            search || sourceFilter || statusFilter
              ? 'Try clearing your search or filter criteria.'
              : 'Add your first paper via arXiv ID, PDF upload, URL, or pasted text to build your research memory.'
          }
          action={
            !search && !sourceFilter && !statusFilter && (
              <Button onClick={() => setShowAdd(true)}><Plus size={16} /> Add your first paper</Button>
            )
          }
        />
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {papers.map((paper) => (
              <PaperCard
                key={paper.id}
                paper={paper}
                onDelete={(p) => setDeleteTarget(p)}
                onRate={(p, initialN) => setRatingTarget({ paper: p, initialRating: initialN || p.rating })}
                onClick={() => setInspectPaperId(paper.id)}
              />
            ))}
          </div>

          {total > PAGE_SIZE && (
            <div className="flex items-center justify-between mt-8 pt-4 border-t border-ink/8">
              <p className="text-xs font-mono text-ink/45">
                Page {page} · Showing {papers.length} of {total} papers
              </p>
              <div className="flex gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  <ChevronLeft size={14} /> Previous
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!hasNext}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next <ChevronRight size={14} />
                </Button>
              </div>
            </div>
          )}
        </>
      )}

      {showAdd && (
        <AddPaperModal onClose={() => setShowAdd(false)} onAdded={handleAdded} />
      )}

      {ratingTarget && (
        <RateModal
          paper={ratingTarget.paper}
          initialRating={ratingTarget.initialRating}
          onClose={() => setRatingTarget(null)}
          onRated={handleRated}
        />
      )}

      {inspectPaperId && (
        <PaperDetailModal
          paperId={inspectPaperId}
          onClose={() => setInspectPaperId(null)}
        />
      )}

      {deleteTarget && (
        <div className="fixed inset-0 bg-ink/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl w-full max-w-sm p-6 shadow-xl float-up">
            <h3 className="font-display text-lg text-ink mb-2">Remove paper?</h3>
            <p className="text-sm text-ink/60 mb-5">
              This will delete <span className="font-medium text-ink">{deleteTarget.title}</span> from MongoDB and remove it from Cognee memory.
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={() => setDeleteTarget(null)}>Cancel</Button>
              <Button variant="danger" size="sm" onClick={confirmDelete}>Remove paper</Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
