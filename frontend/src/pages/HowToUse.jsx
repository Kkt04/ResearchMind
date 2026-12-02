import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  FileText,
  Globe,
  Link2,
  MessageCircleQuestion,
  Network,
  Sparkles,
  Upload,
  FileType,
  AlertTriangle,
} from 'lucide-react'
import PublicNavbar from '../components/layout/PublicNavbar.jsx'
import Card from '../components/ui/Card.jsx'
import Badge from '../components/ui/Badge.jsx'
import Button from '../components/ui/Button.jsx'

const EXAMPLE_PROMPTS = [
  'What are the key contributions of these papers?',
  'Compare the methodologies used in these studies.',
  'What research gaps can be identified across these publications?',
  'How do these papers approach the same problem differently?',
]

const STEPS = [
  {
    id: 1,
    shortTitle: 'Getting Started',
    title: 'Step 1: Getting Started with the Workspace',
    subtitle: 'Enter ResearchMind and understand the three-view research layout.',
  },
  {
    id: 2,
    shortTitle: 'Add Papers',
    title: 'Step 2: Adding Research Papers',
    subtitle: 'Ingest publications via arXiv ID, PDF upload, URL, or pasted text.',
  },
  {
    id: 3,
    shortTitle: 'Knowledge Graph',
    title: 'Step 3: Knowledge Graph & Chunk Processing',
    subtitle: 'How Cognee and MongoDB process and organize your papers asynchronously.',
  },
  {
    id: 4,
    shortTitle: 'Ask Questions',
    title: 'Step 4: Asking Cross-Paper Questions',
    subtitle: 'Filter by scope and analysis mode, stream answers, and try curated prompts.',
  },
  {
    id: 5,
    shortTitle: 'Literature Reviews',
    title: 'Step 5: Generating Literature Reviews',
    subtitle: 'Synthesize 7-section academic drafts with real-time SSE streaming and Markdown export.',
  },
  {
    id: 6,
    shortTitle: 'Sources & Citations',
    title: 'Step 6: Understanding Sources & Citations',
    subtitle: 'Inspect exact cited pages in the Paper Inspector and understand evidence limits.',
  },
]

export default function HowToUse() {
  const [currentStep, setCurrentStep] = useState(0)
  const [ingestTab, setIngestTab] = useState('arxiv')
  const [expandedDetail, setExpandedDetail] = useState(true)
  const [copiedIdx, setCopiedIdx] = useState(null)
  const [selectedStage, setSelectedStage] = useState(3)
  const navigate = useNavigate()

  const step = STEPS[currentStep]
  const progressPct = Math.round(((currentStep + 1) / STEPS.length) * 100)

  const handleCopyPrompt = async (promptText, idx) => {
    try {
      await navigator.clipboard.writeText(promptText)
      setCopiedIdx(idx)
      setTimeout(() => setCopiedIdx(null), 1800)
    } catch {
      // Fallback copy via textarea if clipboard permission is restricted
      const area = document.createElement('textarea')
      area.value = promptText
      document.body.appendChild(area)
      area.select()
      document.execCommand('copy')
      document.body.removeChild(area)
      setCopiedIdx(idx)
      setTimeout(() => setCopiedIdx(null), 1800)
    }
  }

  const pipelineStages = [
    { label: 'queued (0%)', desc: 'Paper record and job document created immediately in MongoDB (HTTP 202).' },
    { label: 'fetching_source (15%)', desc: 'Downloads Atom metadata + PDF from arXiv, reads uploaded PDF, or fetches URL.' },
    { label: 'chunking_content (45%)', desc: 'Splits text into overlapping page-indexed chunks (1,200 chars) with section tags.' },
    { label: 'extracting_metadata (65%)', desc: 'Extracts validated JSON metadata (methodology, datasets, findings, gaps).' },
    { label: 'indexing_knowledge_graph (85%)', desc: 'Calls Cognee add() + cognify() to build entity relationships and insights.' },
    { label: 'completed (100%)', desc: 'Marks paper ready, updates stats, and invalidates cached queries.' },
  ]

  return (
    <div className="min-h-screen bg-paper text-ink flex flex-col">
      <PublicNavbar />

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-8 py-8 sm:py-12">
        {/* Header & Progress Bar */}
        <div className="mb-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
            <div>
              <p className="text-xs font-mono uppercase tracking-wide text-graph-600 mb-1">
                Interactive User Guide
              </p>
              <h1 className="font-display text-3xl sm:text-4xl text-ink">How to use ResearchMind</h1>
            </div>
            <Link
              to="/workspace"
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium bg-graph-500 text-white hover:bg-graph-600 transition-colors self-start"
            >
              Start Researching <ArrowRight size={15} />
            </Link>
          </div>

          <div className="bg-white border border-ink/8 rounded-xl p-4">
            <div className="flex items-center justify-between text-xs font-mono text-ink/60 mb-2">
              <span>Step {currentStep + 1} of {STEPS.length}: {step.shortTitle}</span>
              <span>{progressPct}% complete</span>
            </div>
            <div className="w-full h-2 bg-graph-50 rounded-full overflow-hidden">
              <div
                className="h-full bg-graph-500 transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Step Sidebar Navigation */}
          <aside className="lg:col-span-4 space-y-1.5" aria-label="Guide steps">
            {STEPS.map((item, idx) => {
              const active = idx === currentStep
              const completed = idx < currentStep
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setCurrentStep(idx)}
                  className={`w-full text-left px-4 py-3 rounded-xl border transition-all flex items-center justify-between gap-3 focus:outline-none focus-visible:ring-2 focus-visible:ring-graph-500 ${
                    active
                      ? 'bg-white border-graph-400 shadow-sm text-ink'
                      : 'bg-white/60 border-ink/8 text-ink/65 hover:bg-white hover:text-ink'
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span
                      className={`w-6 h-6 rounded-full text-xs font-mono flex items-center justify-center shrink-0 ${
                        active
                          ? 'bg-graph-500 text-white'
                          : completed
                          ? 'bg-moss-400/15 text-moss-500'
                          : 'bg-ink/5 text-ink/50'
                      }`}
                    >
                      {completed ? <Check size={13} /> : item.id}
                    </span>
                    <span className="text-sm font-medium truncate">{item.shortTitle}</span>
                  </div>
                  {active && <Badge tone="graph">Active</Badge>}
                </button>
              )
            })}
          </aside>

          {/* Active Step Content */}
          <section className="lg:col-span-8">
            <Card className="p-6 sm:p-8 space-y-6">
              <div>
                <h2 className="font-display text-2xl text-ink">{step.title}</h2>
                <p className="text-sm text-ink/60 mt-1">{step.subtitle}</p>
              </div>

              {/* STEP 1 */}
              {currentStep === 0 && (
                <div className="space-y-4">
                  <p className="text-sm text-ink/80 leading-relaxed">
                    Click <strong>Start Researching</strong> or <strong>Launch ResearchMind</strong> to enter the
                    workspace at <code className="font-mono text-xs bg-paper px-1.5 py-0.5 rounded">/workspace</code>.
                    The sidebar organizes your workflow into three views:
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="p-4 rounded-xl bg-paper border border-ink/8">
                      <Network size={18} className="text-graph-500 mb-2" />
                      <p className="font-medium text-sm">Research Library</p>
                      <p className="text-xs text-ink/60 mt-1">Ingest, search, filter, rate, and inspect papers.</p>
                    </div>
                    <div className="p-4 rounded-xl bg-paper border border-ink/8">
                      <MessageCircleQuestion size={18} className="text-graph-500 mb-2" />
                      <p className="font-medium text-sm">Ask Research</p>
                      <p className="text-xs text-ink/60 mt-1">Stream cross-paper answers with saved chat history.</p>
                    </div>
                    <div className="p-4 rounded-xl bg-paper border border-ink/8">
                      <FileText size={18} className="text-graph-500 mb-2" />
                      <p className="font-medium text-sm">Generate Review</p>
                      <p className="text-xs text-ink/60 mt-1">Draft 7-section reviews and export to Markdown.</p>
                    </div>
                  </div>
                  <div className="border border-ink/8 rounded-xl overflow-hidden">
                    <button
                      type="button"
                      onClick={() => setExpandedDetail((v) => !v)}
                      className="w-full px-4 py-3 bg-paper flex items-center justify-between text-xs font-mono uppercase text-ink/70"
                    >
                      <span>Checking Backend & Database Health</span>
                      {expandedDetail ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                    </button>
                    {expandedDetail && (
                      <div className="p-4 text-sm text-ink/75 bg-white">
                        Look at the bottom of the workspace sidebar: a live status indicator polls{' '}
                        <code className="font-mono text-xs bg-paper px-1 py-0.5 rounded">/health</code> and confirms
                        when MongoDB is connected and which LLM provider (<code className="font-mono text-xs">groq</code> or{' '}
                        <code className="font-mono text-xs">anthropic</code>) is active.
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* STEP 2 */}
              {currentStep === 1 && (
                <div className="space-y-4">
                  <p className="text-sm text-ink/80 leading-relaxed">
                    In the <strong>Research Library</strong>, click <strong>+ Add paper</strong> and choose any of
                    the four supported input methods:
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { id: 'arxiv', label: 'arXiv ID / URL', icon: Link2 },
                      { id: 'pdf', label: 'Upload PDF', icon: Upload },
                      { id: 'url', label: 'Web / PDF URL', icon: Globe },
                      { id: 'text', label: 'Paste Text', icon: FileType },
                    ].map(({ id, label, icon: Icon }) => (
                      <button
                        key={id}
                        type="button"
                        onClick={() => setIngestTab(id)}
                        className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                          ingestTab === id
                            ? 'bg-graph-500 text-white'
                            : 'bg-paper border border-ink/10 text-ink/70 hover:border-graph-300'
                        }`}
                      >
                        <Icon size={13} /> {label}
                      </button>
                    ))}
                  </div>
                  <div className="p-4 rounded-xl bg-paper border border-ink/8 text-sm text-ink/80 space-y-2">
                    {ingestTab === 'arxiv' && (
                      <>
                        <p className="font-medium">arXiv ID or Full URL</p>
                        <p className="text-xs text-ink/65">
                          Enter e.g. <code className="font-mono bg-white px-1.5 py-0.5 rounded">1706.03762</code> or{' '}
                          <code className="font-mono bg-white px-1.5 py-0.5 rounded">https://arxiv.org/abs/2005.11401</code>.
                          ResearchMind fetches metadata via the arXiv Atom API and extracts full PDF pages when available
                          (deduplicating repeat arXiv IDs automatically).
                        </p>
                      </>
                    )}
                    {ingestTab === 'pdf' && (
                      <>
                        <p className="font-medium">Local PDF File (up to 20 MB)</p>
                        <p className="text-xs text-ink/65">
                          Upload any research PDF. The backend validates the <code className="font-mono">%PDF-</code>{' '}
                          signature, extracts up to 60 pages with page numbers preserved for citation linking, and accepts
                          optional title/author overrides.
                        </p>
                      </>
                    )}
                    {ingestTab === 'url' && (
                      <>
                        <p className="font-medium">Direct Article or PDF URL</p>
                        <p className="text-xs text-ink/65">
                          Provide an HTTPS link to an HTML paper or direct PDF. ResearchMind strips markup or parses the
                          PDF stream automatically.
                        </p>
                      </>
                    )}
                    {ingestTab === 'text' && (
                      <>
                        <p className="font-medium">Raw Abstract or Full Text</p>
                        <p className="text-xs text-ink/65">
                          Paste at least 20 characters of paper text with an optional title. Ideal for quick notes or
                          preprints copied from an editor.
                        </p>
                      </>
                    )}
                  </div>
                  <p className="text-xs text-ink/60">
                    Submissions return <code className="font-mono">202 Accepted</code> immediately and run in the
                    background so you can continue browsing or add multiple papers at once.
                  </p>
                </div>
              )}

              {/* STEP 3 */}
              {currentStep === 2 && (
                <div className="space-y-4">
                  <p className="text-sm text-ink/80 leading-relaxed">
                    Once submitted, a background task updates MongoDB&apos;s <code className="font-mono text-xs">ingestion_jobs</code>{' '}
                    collection while the Dashboard polls progress every 1.5 seconds. Click any stage below to see what happens:
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {pipelineStages.map((st, idx) => (
                      <button
                        key={st.label}
                        type="button"
                        onClick={() => setSelectedStage(idx)}
                        className={`px-3 py-1.5 rounded-lg text-xs font-mono transition-colors ${
                          selectedStage === idx
                            ? 'bg-ink text-paper'
                            : 'bg-paper border border-ink/10 text-ink/70 hover:border-graph-300'
                        }`}
                      >
                        {st.label}
                      </button>
                    ))}
                  </div>
                  <div className="p-4 rounded-xl bg-graph-50 border border-graph-100 text-sm text-graph-900">
                    <p className="text-xs font-mono uppercase text-graph-600 mb-1">
                      Stage: {pipelineStages[selectedStage].label}
                    </p>
                    <p>{pipelineStages[selectedStage].desc}</p>
                  </div>
                  <p className="text-xs text-ink/60 leading-relaxed">
                    Note: Even if Cognee indexing is skipped (for example, when running without a Cognee LLM key),
                    your paper transitions to <Badge tone="moss">ready</Badge> with{' '}
                    <code className="font-mono">cognee_status=&quot;fallback_only&quot;</code> and remains searchable via
                    MongoDB page chunks.
                  </p>
                </div>
              )}

              {/* STEP 4 */}
              {currentStep === 3 && (
                <div className="space-y-4">
                  <p className="text-sm text-ink/80 leading-relaxed">
                    Open <strong>Ask Research</strong> (<code className="font-mono text-xs">/query</code>). Use the{' '}
                    <strong>Scope</strong> filter to target specific papers or search across the full library, pick an
                    analysis mode (<em>Full Synthesis, Methods, Datasets, Findings, Gaps</em>), and try any prompt below:
                  </p>

                  <div className="space-y-2.5">
                    {EXAMPLE_PROMPTS.map((promptText, idx) => (
                      <div
                        key={promptText}
                        className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-3.5 rounded-xl bg-paper border border-ink/8"
                      >
                        <span className="text-sm text-ink/85">&ldquo;{promptText}&rdquo;</span>
                        <div className="flex items-center gap-2 shrink-0">
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => handleCopyPrompt(promptText, idx)}
                          >
                            {copiedIdx === idx ? <Check size={13} /> : <Copy size={13} />}
                            {copiedIdx === idx ? 'Copied' : 'Copy'}
                          </Button>
                          <Button
                            variant="primary"
                            size="sm"
                            onClick={() => navigate(`/query?q=${encodeURIComponent(promptText)}`)}
                          >
                            Try in Chat
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* STEP 5 */}
              {currentStep === 4 && (
                <div className="space-y-4">
                  <p className="text-sm text-ink/80 leading-relaxed">
                    Open <strong>Generate Review</strong> (<code className="font-mono text-xs">/review</code>), enter a
                    title, an optional focus area, and optionally select specific papers. Click{' '}
                    <strong>Generate review</strong> to stream a structured draft covering seven academic sections:
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs font-mono">
                    {[
                      '1. Introduction & Scope',
                      '2. Methodology Landscape',
                      '3. Datasets & Evaluation Benchmarks',
                      '4. Key Findings & Comparative Analysis',
                      '5. Common Limitations & Challenges',
                      '6. Research Gaps & Future Directions',
                      '7. Conclusion',
                    ].map((sec) => (
                      <div key={sec} className="px-3 py-2 rounded-lg bg-paper border border-ink/8 text-ink/80">
                        {sec}
                      </div>
                    ))}
                  </div>
                  <p className="text-xs text-ink/65 leading-relaxed">
                    Higher-rated papers (4–5 stars) receive stronger emphasis during synthesis. Completed reviews are
                    saved in MongoDB under <strong>Saved Reviews</strong> and can be exported as a clean{' '}
                    <code className="font-mono">.md</code> file.
                  </p>
                </div>
              )}

              {/* STEP 6 */}
              {currentStep === 5 && (
                <div className="space-y-4">
                  <p className="text-sm text-ink/80 leading-relaxed">
                    Every grounded answer includes clickable citation badges beneath the response. Clicking a citation
                    opens the <strong>Paper Inspector</strong> directly to the referenced page and highlights the
                    supporting excerpt.
                  </p>
                  <div className="p-4 rounded-xl bg-paper border border-ink/8 space-y-2.5">
                    <p className="text-[11px] font-mono uppercase text-ink/45">Example Citation Badge</p>
                    <div className="inline-flex items-center gap-1.5 text-xs font-mono px-3 py-1.5 rounded-full bg-graph-50 text-graph-600 border border-graph-100">
                      <BookOpen size={12} /> [1] Attention Is All You Need · p. 8
                    </div>
                  </div>
                  <div className="p-4 rounded-xl bg-rust-400/10 border border-rust-400/20 flex items-start gap-2.5 text-xs text-ink/80 leading-relaxed">
                    <AlertTriangle size={16} className="text-rust-500 shrink-0 mt-0.5" />
                    <div>
                      <strong>Evidence Grounding & Limitations:</strong> Answers are constrained strictly to retrieved
                      excerpts and Cognee graph insights. When your library does not cover a topic, ResearchMind flags{' '}
                      <em>Low / insufficient evidence</em> and abstains rather than fabricating references. Always review
                      the highlighted source passage before citing in published work.
                    </div>
                  </div>
                </div>
              )}

              {/* Previous / Next Controls */}
              <div className="pt-5 border-t border-ink/8 flex flex-wrap items-center justify-between gap-3">
                <Button
                  variant="ghost"
                  disabled={currentStep === 0}
                  onClick={() => setCurrentStep((s) => Math.max(0, s - 1))}
                >
                  <ArrowLeft size={15} /> Previous
                </Button>

                {currentStep < STEPS.length - 1 ? (
                  <Button onClick={() => setCurrentStep((s) => Math.min(STEPS.length - 1, s + 1))}>
                    Next step <ArrowRight size={15} />
                  </Button>
                ) : (
                  <Link
                    to="/workspace"
                    className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-medium bg-graph-500 text-white hover:bg-graph-600 transition-colors"
                  >
                    <Sparkles size={15} /> Start Researching
                  </Link>
                )}
              </div>
            </Card>
          </section>
        </div>
      </main>
    </div>
  )
}
