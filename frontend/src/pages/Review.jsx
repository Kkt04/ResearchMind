import { useCallback, useEffect, useRef, useState } from 'react'
import {
  FileText,
  Sparkles,
  Loader2,
  Download,
  Square,
  AlertCircle,
  BookOpen,
  History,
  Trash2,
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import Button from '../components/ui/Button.jsx'
import Card from '../components/ui/Card.jsx'
import EmptyState from '../components/ui/EmptyState.jsx'
import PaperDetailModal from '../components/features/PaperDetailModal.jsx'
import { streamReview, getReviews, deleteReview, getPapers } from '../lib/api.js'

export default function Review() {
  const [title, setTitle] = useState('Literature Review')
  const [focusArea, setFocusArea] = useState('')
  const [loading, setLoading] = useState(false)
  const [streamingText, setStreamingText] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [savedReviews, setSavedReviews] = useState([])
  const [showSaved, setShowSaved] = useState(false)
  const [papers, setPapers] = useState([])
  const [selectedPaperIds, setSelectedPaperIds] = useState([])
  const [inspectTarget, setInspectTarget] = useState(null)
  const abortRef = useRef(null)

  const loadMetadata = useCallback(async () => {
    try {
      const [revRes, papersRes] = await Promise.all([
        getReviews({ page: 1, limit: 15 }),
        getPapers({ page: 1, limit: 50 }),
      ])
      setSavedReviews(revRes.data.reviews || [])
      setPapers((papersRes.data.papers || []).filter((p) => p.status !== 'failed'))
    } catch {
      // ignore initial fetch failures
    }
  }, [])

  useEffect(() => {
    loadMetadata()
  }, [loadMetadata])

  const togglePaper = (id) => {
    setSelectedPaperIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    )
  }

  const handleGenerate = async () => {
    setLoading(true)
    setError('')
    setResult(null)
    setStreamingText('')

    const controller = new AbortController()
    abortRef.current = controller
    let metaCitations = []

    try {
      await streamReview(
        {
          title: title.trim() || 'Literature Review',
          focus_area: focusArea.trim(),
          paper_ids: selectedPaperIds.length > 0 ? selectedPaperIds : null,
        },
        {
          signal: controller.signal,
          onMeta: (meta) => {
            metaCitations = meta.citations || []
          },
          onToken: (token) => {
            setStreamingText((prev) => prev + token)
          },
          onDone: (done) => {
            setResult({
              ...done,
              citations: done.citations || metaCitations,
            })
            setStreamingText('')
            loadMetadata()
          },
          onError: (err) => {
            setError(err.message || 'Review streaming failed')
          },
        }
      )
    } catch (err) {
      if (err.name !== 'AbortError') {
        setError(err.message || 'Failed to generate literature review')
      }
    } finally {
      setLoading(false)
      abortRef.current = null
    }
  }

  const handleDeleteSaved = async (e, id) => {
    e.stopPropagation()
    try {
      await deleteReview(id)
      setSavedReviews((prev) => prev.filter((r) => r.id !== id))
      if (result?.id === id) setResult(null)
    } catch {
      // ignore
    }
  }

  const downloadMarkdown = () => {
    if (!result) return
    const md =
      `# ${result.title}\n\n` +
      (result.sections || []).map((s) => `## ${s.heading}\n\n${s.content}`).join('\n\n')
    const blob = new Blob([md], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${(result.title || 'Literature_Review').replace(/\s+/g, '_')}.md`
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-8 py-8 sm:py-10">
      <header className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 mb-8">
        <div>
          <div className="flex items-center gap-2 text-graph-500 mb-2">
            <FileText size={16} />
            <span className="text-xs font-mono font-medium uppercase tracking-wide">
              Source-Grounded Synthesis
            </span>
          </div>
          <h1 className="font-display text-2xl sm:text-3xl text-ink">Generate a literature review</h1>
          <p className="text-ink/50 mt-1.5 text-sm">
            Synthesizes methodology, benchmarks, limitations, and research gaps across your collection.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => setShowSaved((s) => !s)} className="self-start">
          <History size={14} /> Saved Reviews ({savedReviews.length})
        </Button>
      </header>

      {showSaved && (
        <Card className="p-4 mb-6">
          <p className="text-xs font-mono uppercase text-ink/45 mb-2.5">Saved Literature Reviews (MongoDB)</p>
          {savedReviews.length === 0 ? (
            <p className="text-xs text-ink/45">No saved reviews yet.</p>
          ) : (
            <div className="space-y-1.5 max-h-48 overflow-y-auto">
              {savedReviews.map((rev) => (
                <div
                  key={rev.id}
                  onClick={() => { setResult(rev); setShowSaved(false) }}
                  className="flex items-center justify-between px-3 py-2 rounded-lg hover:bg-paper cursor-pointer text-xs"
                >
                  <div className="truncate pr-2">
                    <span className="font-medium text-ink">{rev.title}</span>
                    <span className="text-ink/40 font-mono ml-2">· {rev.total_papers} papers</span>
                  </div>
                  <button
                    onClick={(e) => handleDeleteSaved(e, rev.id)}
                    className="text-ink/30 hover:text-rust-500 p-1"
                    aria-label="Delete review"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      <Card className="p-5 sm:p-6 mb-8">
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-medium text-ink/60 mb-1.5 block">Review title</label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full px-3.5 py-2.5 text-sm border border-ink/12 rounded-lg focus:outline-none focus:ring-2 focus:ring-graph-400/40"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-ink/60 mb-1.5 block">Focus area (optional)</label>
              <input
                value={focusArea}
                onChange={(e) => setFocusArea(e.target.value)}
                placeholder="e.g. efficient long-context transformers"
                className="w-full px-3.5 py-2.5 text-sm border border-ink/12 rounded-lg focus:outline-none focus:ring-2 focus:ring-graph-400/40"
              />
            </div>
          </div>

          {papers.length > 0 && (
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-xs font-medium text-ink/60">
                  Include papers ({selectedPaperIds.length === 0 ? 'All ready papers' : `${selectedPaperIds.length} selected`})
                </label>
                {selectedPaperIds.length > 0 && (
                  <button onClick={() => setSelectedPaperIds([])} className="text-xs text-graph-600 hover:underline">
                    Select all
                  </button>
                )}
              </div>
              <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto">
                {papers.map((p) => {
                  const selected = selectedPaperIds.includes(p.id)
                  return (
                    <button
                      key={p.id}
                      onClick={() => togglePaper(p.id)}
                      className={`text-xs px-2.5 py-1 rounded-lg border truncate max-w-[230px] transition-colors ${
                        selected
                          ? 'bg-graph-500 text-white border-graph-500'
                          : 'bg-paper text-ink/70 border-ink/10 hover:border-graph-300'
                      }`}
                      title={p.title}
                    >
                      {p.title}
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 text-xs text-rust-500 bg-rust-400/10 px-3 py-2.5 rounded-lg">
              <AlertCircle size={14} /> {error}
            </div>
          )}

          <div className="flex gap-2">
            <Button onClick={handleGenerate} disabled={loading} className="flex-1">
              {loading ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
              {loading ? 'Streaming literature review...' : 'Generate review'}
            </Button>
            {loading && (
              <Button variant="danger" onClick={() => abortRef.current?.abort()}>
                <Square size={15} /> Stop
              </Button>
            )}
          </div>
        </div>
      </Card>

      {streamingText && (
        <Card className="p-6 mb-6 float-up">
          <p className="text-xs font-mono text-graph-600 uppercase mb-3 flex items-center gap-2">
            <Loader2 size={12} className="animate-spin" /> Live Streaming Draft
          </p>
          <div className="prose prose-sm max-w-none text-ink/80 leading-relaxed">
            <ReactMarkdown>{streamingText}</ReactMarkdown>
          </div>
        </Card>
      )}

      {!result && !loading && !streamingText && (
        <EmptyState
          icon={FileText}
          title="No review generated yet"
          description="Generate a structured draft synthesizing methodology, datasets, findings, and gaps across your ingested papers."
        />
      )}

      {result && (
        <div className="float-up space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-2xl text-ink">{result.title}</h2>
              <p className="text-xs text-ink/45 font-mono mt-1">
                Synthesized from {result.total_papers} paper{result.total_papers !== 1 ? 's' : ''}
                {result.model_used ? ` · ${result.model_used}` : ''}
              </p>
            </div>
            <Button variant="secondary" size="sm" onClick={downloadMarkdown} className="self-start">
              <Download size={14} /> Export .md
            </Button>
          </div>

          {result.citations?.length > 0 && (
            <Card className="p-4">
              <p className="text-[11px] font-mono uppercase text-ink/45 mb-2">
                Cited References (click to inspect paper)
              </p>
              <div className="flex flex-wrap gap-1.5">
                {result.citations.map((cit, idx) => (
                  <button
                    key={`${cit.paper_id}-${idx}`}
                    onClick={() =>
                      setInspectTarget({
                        paperId: cit.paper_id,
                        page: cit.page_number,
                        excerpt: cit.excerpt,
                      })
                    }
                    className="inline-flex items-center gap-1 text-xs font-mono px-2.5 py-1 rounded-full bg-graph-50 text-graph-600 hover:bg-graph-100 transition-colors"
                  >
                    <BookOpen size={11} />
                    <span className="truncate max-w-[240px]">
                      [{idx + 1}] {cit.title} {cit.year ? `(${cit.year})` : ''}
                    </span>
                  </button>
                ))}
              </div>
            </Card>
          )}

          <div className="space-y-4">
            {(result.sections || []).map((section, i) => (
              <Card key={i} className="p-6">
                <h3 className="font-display text-lg text-graph-600 mb-3">{section.heading}</h3>
                <div className="prose prose-sm max-w-none text-ink/80 leading-relaxed prose-strong:text-ink">
                  <ReactMarkdown>{section.content}</ReactMarkdown>
                </div>
              </Card>
            ))}
          </div>
        </div>
      )}

      {inspectTarget && (
        <PaperDetailModal
          paperId={inspectTarget.paperId}
          highlightPage={inspectTarget.page}
          highlightExcerpt={inspectTarget.excerpt}
          onClose={() => setInspectTarget(null)}
        />
      )}
    </div>
  )
}
