import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Send,
  Loader2,
  MessageCircleQuestion,
  Square,
  Plus,
  Trash2,
  History,
  AlertTriangle,
  BookOpen,
  Filter,
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import Button from '../components/ui/Button.jsx'
import PaperDetailModal from '../components/features/PaperDetailModal.jsx'
import {
  streamChat,
  getConversations,
  getConversation,
  deleteConversation,
  getPapers,
} from '../lib/api.js'

const SUGGESTIONS = [
  'Which papers use transformer-based architectures?',
  'What are the common research gaps across these studies?',
  'Compare datasets and benchmarks evaluated across papers',
  'Summarize quantitative accuracy findings with citations',
]

const MODES = [
  { id: 'full', label: 'Full Synthesis' },
  { id: 'methods', label: 'Methods' },
  { id: 'datasets', label: 'Datasets' },
  { id: 'findings', label: 'Findings' },
  { id: 'gaps', label: 'Gaps' },
]

export default function Query() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState(() => searchParams.get('q') || '')
  const [streaming, setStreaming] = useState(false)
  const [mode, setMode] = useState('full')
  const [conversationId, setConversationId] = useState(null)
  const [conversations, setConversations] = useState([])
  const [showHistory, setShowHistory] = useState(false)
  const [papers, setPapers] = useState([])
  const [selectedPaperIds, setSelectedPaperIds] = useState([])
  const [showScope, setShowScope] = useState(false)
  const [error, setError] = useState('')
  const [inspectTarget, setInspectTarget] = useState(null)
  const abortRef = useRef(null)
  const bottomRef = useRef(null)

  const loadSidebarData = useCallback(async () => {
    try {
      const [convRes, papersRes] = await Promise.all([
        getConversations({ page: 1, limit: 20 }),
        getPapers({ page: 1, limit: 50 }),
      ])
      setConversations(convRes.data.conversations || [])
      setPapers((papersRes.data.papers || []).filter((p) => p.status !== 'failed'))
    } catch {
      // non-fatal on initial load
    }
  }, [])

  useEffect(() => {
    loadSidebarData()
    if (searchParams.get('q')) {
      setSearchParams({}, { replace: true })
    }
  }, [loadSidebarData, searchParams, setSearchParams])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, streaming])

  const startNewChat = () => {
    abortRef.current?.abort()
    setStreaming(false)
    setConversationId(null)
    setMessages([])
    setError('')
  }

  const openConversation = async (id) => {
    try {
      setError('')
      const res = await getConversation(id)
      setConversationId(res.data.id)
      setMode(res.data.mode || 'full')
      setSelectedPaperIds(res.data.paper_ids || [])
      setMessages(res.data.messages || [])
      setShowHistory(false)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load conversation')
    }
  }

  const handleDeleteConversation = async (e, id) => {
    e.stopPropagation()
    try {
      await deleteConversation(id)
      setConversations((prev) => prev.filter((c) => c.id !== id))
      if (conversationId === id) startNewChat()
    } catch {
      // ignore
    }
  }

  const togglePaperScope = (id) => {
    setSelectedPaperIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    )
  }

  const stopStreaming = () => {
    abortRef.current?.abort()
    setStreaming(false)
  }

  const send = async (textOverride) => {
    const q = (textOverride ?? input).trim()
    if (!q || streaming) return

    setError('')
    const historySnapshot = messages.map((m) => ({ role: m.role, content: m.content }))
    const userMsg = { role: 'user', content: q }
    const assistantPlaceholder = {
      role: 'assistant',
      content: '',
      citations: [],
      insufficient_evidence: false,
    }

    setMessages((prev) => [...prev, userMsg, assistantPlaceholder])
    setInput('')
    setStreaming(true)

    const controller = new AbortController()
    abortRef.current = controller

    try {
      await streamChat(
        {
          message: q,
          history: historySnapshot,
          conversation_id: conversationId,
          paper_ids: selectedPaperIds.length > 0 ? selectedPaperIds : null,
          mode,
        },
        {
          signal: controller.signal,
          onMeta: (meta) => {
            if (meta.conversation_id) setConversationId(meta.conversation_id)
            setMessages((prev) => {
              const next = [...prev]
              const last = next[next.length - 1]
              if (last?.role === 'assistant') {
                next[next.length - 1] = {
                  ...last,
                  citations: meta.citations || [],
                  insufficient_evidence: Boolean(meta.insufficient_evidence),
                }
              }
              return next
            })
          },
          onToken: (token) => {
            setMessages((prev) => {
              const next = [...prev]
              const last = next[next.length - 1]
              if (last?.role === 'assistant') {
                next[next.length - 1] = { ...last, content: (last.content || '') + token }
              }
              return next
            })
          },
          onDone: (done) => {
            if (done.conversation_id) setConversationId(done.conversation_id)
            setMessages((prev) => {
              const next = [...prev]
              const last = next[next.length - 1]
              if (last?.role === 'assistant') {
                next[next.length - 1] = {
                  ...last,
                  content: done.response || last.content,
                  citations: done.citations || last.citations || [],
                  insufficient_evidence: Boolean(done.insufficient_evidence),
                }
              }
              return next
            })
            loadSidebarData()
          },
          onError: (err) => {
            setError(err.message || 'Streaming error occurred')
          },
        }
      )
    } catch (err) {
      if (err.name === 'AbortError') {
        setMessages((prev) => {
          const next = [...prev]
          const last = next[next.length - 1]
          if (last?.role === 'assistant' && !last.content) {
            next[next.length - 1] = { ...last, content: '_Generation stopped by user._' }
          }
          return next
        })
      } else {
        setError(err.message || 'Connection interrupted while streaming response.')
        setMessages((prev) => {
          const next = [...prev]
          const last = next[next.length - 1]
          if (last?.role === 'assistant' && !last.content) {
            next[next.length - 1] = {
              ...last,
              content: 'Unable to complete response. Check backend connectivity and try again.',
            }
          }
          return next
        })
      }
    } finally {
      setStreaming(false)
      abortRef.current = null
    }
  }

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-8 py-6 sm:py-8 flex flex-col h-[calc(100vh-56px)] lg:h-screen">
      <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4 pb-4 border-b border-ink/8">
        <div>
          <div className="flex items-center gap-2 text-graph-500 mb-1">
            <MessageCircleQuestion size={16} />
            <span className="text-xs font-mono font-medium uppercase tracking-wide">
              Grounded Agent · SSE Streaming
            </span>
          </div>
          <h1 className="font-display text-2xl sm:text-3xl text-ink">Ask your research</h1>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" onClick={() => setShowScope((s) => !s)}>
            <Filter size={14} />
            Scope {selectedPaperIds.length > 0 ? `(${selectedPaperIds.length})` : '(All)'}
          </Button>
          <Button variant="secondary" size="sm" onClick={() => setShowHistory((h) => !h)}>
            <History size={14} /> History ({conversations.length})
          </Button>
          <Button variant="ghost" size="sm" onClick={startNewChat}>
            <Plus size={14} /> New chat
          </Button>
        </div>
      </header>

      {showScope && (
        <div className="mb-4 p-3.5 bg-white border border-ink/10 rounded-xl shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-mono uppercase text-ink/50">Filter papers in scope</span>
            {selectedPaperIds.length > 0 && (
              <button
                onClick={() => setSelectedPaperIds([])}
                className="text-xs text-graph-600 hover:underline"
              >
                Reset to all
              </button>
            )}
          </div>
          {papers.length === 0 ? (
            <p className="text-xs text-ink/45">No ingested papers available.</p>
          ) : (
            <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto">
              {papers.map((p) => {
                const active = selectedPaperIds.includes(p.id)
                return (
                  <button
                    key={p.id}
                    onClick={() => togglePaperScope(p.id)}
                    className={`text-xs px-2.5 py-1 rounded-lg border transition-colors truncate max-w-[220px] ${
                      active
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
          )}
        </div>
      )}

      {showHistory && (
        <div className="mb-4 p-3.5 bg-white border border-ink/10 rounded-xl shadow-sm max-h-52 overflow-y-auto">
          <p className="text-xs font-mono uppercase text-ink/50 mb-2">Saved Conversations (MongoDB)</p>
          {conversations.length === 0 ? (
            <p className="text-xs text-ink/45">No saved conversations yet.</p>
          ) : (
            <div className="space-y-1.5">
              {conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => openConversation(c.id)}
                  className={`flex items-center justify-between px-3 py-2 rounded-lg cursor-pointer text-xs transition-colors ${
                    conversationId === c.id ? 'bg-graph-50 text-graph-900' : 'hover:bg-paper text-ink/75'
                  }`}
                >
                  <div className="truncate pr-2">
                    <span className="font-medium">{c.title}</span>
                    <span className="text-ink/40 font-mono ml-2">({c.message_count} msgs)</span>
                  </div>
                  <button
                    onClick={(e) => handleDeleteConversation(e, c.id)}
                    className="text-ink/30 hover:text-rust-500 p-1"
                    aria-label="Delete conversation"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 mb-4">
        {MODES.map((m) => (
          <button
            key={m.id}
            onClick={() => setMode(m.id)}
            className={`px-3 py-1 rounded-full text-xs font-mono transition-colors ${
              mode === m.id
                ? 'bg-ink text-paper'
                : 'bg-white border border-ink/10 text-ink/60 hover:border-graph-300'
            }`}
          >
            {m.label}
          </button>
        ))}
      </div>

      {error && (
        <div className="mb-3 flex items-center gap-2 text-xs text-rust-500 bg-rust-400/10 border border-rust-400/20 px-3.5 py-2.5 rounded-xl">
          <AlertTriangle size={14} /> {error}
        </div>
      )}

      <div className="flex-1 overflow-y-auto scrollbar-thin space-y-5 pb-4 pr-1">
        {messages.length === 0 && (
          <div className="pt-4">
            <p className="text-xs font-medium text-ink/45 mb-3">Try asking across your library</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  className="text-left text-sm px-4 py-3 rounded-xl bg-white border border-ink/8 hover:border-graph-300 hover:bg-graph-50/40 transition-colors text-ink/75"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => {
          const isLastAssistant = streaming && i === messages.length - 1 && m.role === 'assistant'
          return (
            <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'} float-up`}>
              <div
                className={`max-w-[92%] sm:max-w-[85%] rounded-2xl px-4 py-3.5 ${
                  m.role === 'user' ? 'bg-graph-500 text-white' : 'bg-white border border-ink/8 shadow-sm'
                }`}
              >
                {m.role === 'assistant' && m.insufficient_evidence && (
                  <div className="flex items-center gap-1.5 text-[11px] font-mono text-rust-500 bg-rust-400/10 px-2.5 py-1 rounded-lg mb-2.5">
                    <AlertTriangle size={12} /> Low / insufficient evidence in library
                  </div>
                )}

                {m.role === 'assistant' ? (
                  <div className="prose prose-sm max-w-none text-ink/85 prose-headings:text-ink prose-strong:text-ink">
                    {m.content ? (
                      <ReactMarkdown>{m.content}</ReactMarkdown>
                    ) : (
                      <span className="inline-flex items-center gap-2 text-ink/45 text-xs">
                        <Loader2 size={13} className="animate-spin" /> Retrieving & synthesizing...
                      </span>
                    )}
                    {isLastAssistant && m.content && (
                      <span className="inline-block w-1.5 h-4 bg-graph-500 ml-1 animate-pulse align-middle" />
                    )}
                  </div>
                ) : (
                  <p className="text-sm whitespace-pre-wrap">{m.content}</p>
                )}

                {m.citations?.length > 0 && (
                  <div className="mt-3 pt-3 border-t border-ink/8">
                    <p className="text-[10px] font-mono uppercase text-ink/40 mb-1.5">
                      Traceable Sources (click to inspect)
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {m.citations.map((cit, idx) => (
                        <button
                          key={`${cit.paper_id}-${idx}`}
                          onClick={() =>
                            setInspectTarget({
                              paperId: cit.paper_id,
                              page: cit.page_number,
                              excerpt: cit.excerpt,
                            })
                          }
                          className="inline-flex items-center gap-1 text-[11px] font-mono px-2.5 py-1 rounded-full bg-graph-50 text-graph-600 hover:bg-graph-100 transition-colors text-left"
                          title={`${cit.title} (${cit.year || 'N/A'}, p. ${cit.page_number || 1})`}
                        >
                          <BookOpen size={11} />
                          <span className="truncate max-w-[180px]">
                            [{idx + 1}] {cit.title}
                          </span>
                          {cit.page_number ? <span className="opacity-70">· p.{cit.page_number}</span> : null}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )
        })}

        <div ref={bottomRef} />
      </div>

      <div className="border-t border-ink/8 pt-3 bg-paper">
        <div className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && send()}
            placeholder="Ask a cross-paper research question..."
            disabled={streaming}
            className="flex-1 px-4 py-3 text-sm bg-white border border-ink/12 rounded-xl focus:outline-none focus:ring-2 focus:ring-graph-400/40 disabled:opacity-60"
          />
          {streaming ? (
            <Button variant="danger" onClick={stopStreaming} title="Stop streaming">
              <Square size={15} />
            </Button>
          ) : (
            <Button onClick={() => send()} disabled={!input.trim()}>
              <Send size={16} />
            </Button>
          )}
        </div>
      </div>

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
