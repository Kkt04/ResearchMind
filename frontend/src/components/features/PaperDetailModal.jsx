import { useEffect, useState } from 'react'
import { X, ExternalLink, Star, BookOpen, AlertCircle } from 'lucide-react'
import Badge from '../ui/Badge.jsx'
import Spinner from '../ui/Spinner.jsx'
import { getPaper } from '../../lib/api.js'

export default function PaperDetailModal({ paperId, highlightPage = null, highlightExcerpt = '', onClose }) {
  const [paper, setPaper] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [chunkSearch, setChunkSearch] = useState('')

  useEffect(() => {
    if (!paperId) return
    let active = true
    setLoading(true)
    setError('')
    getPaper(paperId)
      .then((res) => {
        if (active) setPaper(res.data)
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Failed to load paper details')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [paperId])

  if (!paperId) return null

  const filteredChunks = (paper?.chunks || []).filter((c) => {
    if (!chunkSearch.trim()) return true
    const q = chunkSearch.toLowerCase()
    return (
      (c.text || '').toLowerCase().includes(q) ||
      (c.section || '').toLowerCase().includes(q) ||
      String(c.page_number).includes(q)
    )
  })

  return (
    <div className="fixed inset-0 bg-ink/45 backdrop-blur-sm z-50 flex items-center justify-center p-3 sm:p-6">
      <div className="bg-white rounded-2xl w-full max-w-3xl max-h-[90vh] flex flex-col shadow-2xl float-up">
        <div className="flex items-start justify-between gap-4 px-6 py-5 border-b border-ink/8">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 mb-1.5">
              {paper && (
                <>
                  <Badge tone={paper.status === 'ready' ? 'moss' : paper.status === 'failed' ? 'rust' : 'graph'}>
                    {paper.status}
                  </Badge>
                  <Badge tone="neutral">{paper.source}</Badge>
                  {paper.cognee_status && (
                    <Badge tone="graph">KG: {paper.cognee_status}</Badge>
                  )}
                </>
              )}
            </div>
            <h2 className="font-display text-xl text-ink leading-snug">
              {loading ? 'Loading paper...' : paper?.title || 'Paper Details'}
            </h2>
            {paper?.authors && (
              <p className="text-xs font-mono text-ink/50 mt-1">
                {paper.authors} {paper.year ? `· ${paper.year}` : ''}
              </p>
            )}
          </div>
          <button onClick={onClose} className="text-ink/40 hover:text-ink p-1" aria-label="Close modal">
            <X size={20} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5 scrollbar-thin">
          {loading ? (
            <div className="flex justify-center py-16">
              <Spinner size={26} className="text-graph-500" />
            </div>
          ) : error ? (
            <div className="flex items-center gap-2 text-sm text-rust-500 bg-rust-400/10 p-4 rounded-xl">
              <AlertCircle size={16} /> {error}
            </div>
          ) : paper && (
            <>
              {highlightExcerpt && (
                <div className="bg-graph-50 border border-graph-100 rounded-xl p-4">
                  <p className="text-[11px] font-mono font-semibold text-graph-600 uppercase mb-1">
                    Cited Passage {highlightPage ? `(Page ${highlightPage})` : ''}
                  </p>
                  <p className="text-sm text-ink/80 leading-relaxed">{highlightExcerpt}</p>
                </div>
              )}

              {paper.abstract && (
                <section>
                  <h3 className="text-xs font-mono uppercase tracking-wide text-ink/45 mb-1.5">Abstract</h3>
                  <p className="text-sm text-ink/80 leading-relaxed">{paper.abstract}</p>
                </section>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {[
                  { label: 'Methodology', value: paper.methodology },
                  { label: 'Datasets', value: paper.dataset },
                  { label: 'Key Findings', value: paper.key_findings },
                  { label: 'Limitations', value: paper.limitations },
                  { label: 'Research Gaps', value: paper.research_gaps },
                ].map((item) => item.value && (
                  <div key={item.label} className="bg-paper border border-ink/8 rounded-xl p-3.5">
                    <p className="text-[11px] font-mono uppercase text-ink/45 mb-1">{item.label}</p>
                    <p className="text-xs text-ink/80 leading-relaxed">{item.value}</p>
                  </div>
                ))}
              </div>

              {(paper.tags?.length > 0 || paper.rating) && (
                <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-ink/8">
                  <div className="flex flex-wrap gap-1.5">
                    {(paper.tags || []).map((t) => (
                      <Badge key={t} tone="neutral">#{t}</Badge>
                    ))}
                  </div>
                  {paper.rating && (
                    <div className="flex items-center gap-1 text-xs font-mono text-graph-600">
                      <Star size={13} className="fill-graph-500 text-graph-500" />
                      <span>{paper.rating}/5</span>
                    </div>
                  )}
                </div>
              )}

              <section className="pt-2 border-t border-ink/8">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
                  <div className="flex items-center gap-2">
                    <BookOpen size={15} className="text-graph-500" />
                    <h3 className="text-xs font-mono uppercase tracking-wide text-ink/60">
                      Indexed Excerpts ({paper.chunks?.length || 0} chunks · {paper.page_count || 1} pages)
                    </h3>
                  </div>
                  {paper.chunks?.length > 0 && (
                    <input
                      value={chunkSearch}
                      onChange={(e) => setChunkSearch(e.target.value)}
                      placeholder="Filter chunks..."
                      className="px-3 py-1.5 text-xs border border-ink/12 rounded-lg focus:outline-none focus:ring-2 focus:ring-graph-400/40"
                    />
                  )}
                </div>

                {filteredChunks.length === 0 ? (
                  <p className="text-xs text-ink/45 py-4">No matching indexed chunks found.</p>
                ) : (
                  <div className="space-y-2.5 max-h-64 overflow-y-auto scrollbar-thin pr-1">
                    {filteredChunks.map((chunk) => {
                      const isMatch = highlightPage && chunk.page_number === highlightPage
                      return (
                        <div
                          key={chunk.chunk_id}
                          className={`p-3 rounded-xl border text-xs leading-relaxed ${
                            isMatch ? 'border-graph-400 bg-graph-50/60' : 'border-ink/8 bg-paper/60'
                          }`}
                        >
                          <div className="flex items-center justify-between text-[11px] font-mono text-ink/45 mb-1">
                            <span>Page {chunk.page_number} · {chunk.section || 'Body'}</span>
                            <span>#{chunk.chunk_id}</span>
                          </div>
                          <p className="text-ink/80 whitespace-pre-line">{chunk.text}</p>
                        </div>
                      )
                    })}
                  </div>
                )}
              </section>
            </>
          )}
        </div>

        <div className="flex items-center justify-between px-6 py-4 border-t border-ink/8 bg-paper/40 rounded-b-2xl">
          <div>
            {paper?.source_url && (
              <a
                href={paper.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 text-xs font-medium text-graph-600 hover:underline"
              >
                Open original source <ExternalLink size={13} />
              </a>
            )}
          </div>
          <button
            onClick={onClose}
            className="px-4 py-2 text-xs font-medium bg-ink text-paper rounded-lg hover:bg-ink/90"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  )
}
