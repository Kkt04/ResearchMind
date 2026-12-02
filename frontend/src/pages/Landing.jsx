import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  ArrowRight,
  BookOpen,
  FileText,
  Layers,
  MessageCircleQuestion,
  Network,
  ShieldCheck,
  Sparkles,
  Upload,
  CheckCircle2,
  Github,
} from 'lucide-react'
import PublicNavbar from '../components/layout/PublicNavbar.jsx'
import Card from '../components/ui/Card.jsx'
import Badge from '../components/ui/Badge.jsx'
import PaperCard from '../components/features/PaperCard.jsx'

const FEATURES = [
  {
    icon: Upload,
    title: 'Intelligent Paper Ingestion',
    description:
      'Submit arXiv IDs/URLs, upload PDFs up to 20 MB, fetch web articles, or paste text. Background workers parse page-by-page text and structured metadata without blocking the UI.',
  },
  {
    icon: Network,
    title: 'Knowledge Graph Powered Research',
    description:
      'Cognee structures methodology, datasets, findings, limitations, and research gaps into a persistent knowledge graph alongside credibility ratings.',
  },
  {
    icon: MessageCircleQuestion,
    title: 'Cross-Paper Question Answering',
    description:
      'Ask focused questions across your entire library or a filtered subset of papers with dedicated modes for methods, datasets, findings, and gaps.',
  },
  {
    icon: FileText,
    title: 'AI-Powered Literature Reviews',
    description:
      'Stream structured 7-section academic reviews in real time, synthesizing agreements, trade-offs, and open problems with one-click Markdown export.',
  },
  {
    icon: ShieldCheck,
    title: 'Source-Grounded Citations',
    description:
      'Every answer maps inline citations to retrieved paper excerpts and page numbers, clicking straight into the Paper Inspector—and abstains when evidence is missing.',
  },
  {
    icon: Layers,
    title: 'Persistent Research Library',
    description:
      'Backed by MongoDB with search, status/source filtering, pagination, saved chat threads, and review history across sessions.',
  },
]

const WORKFLOW_STEPS = [
  {
    step: '01',
    title: 'Add Research Papers',
    description: 'Upload PDFs, enter arXiv IDs, provide article URLs, or paste raw abstracts and full text.',
  },
  {
    step: '02',
    title: 'Build Your Knowledge Space',
    description: 'Background jobs chunk pages into MongoDB, extract metadata, and index entities in Cognee.',
  },
  {
    step: '03',
    title: 'Ask Research Questions',
    description: 'Query across multiple publications with real-time SSE streaming and verified inline citations.',
  },
  {
    step: '04',
    title: 'Generate Literature Reviews',
    description: 'Draft structured multi-paper reviews weighted by credibility ratings and export to Markdown.',
  },
]

const SAMPLE_PREVIEW_PAPERS = [
  {
    id: 'preview-1',
    title: 'Attention Is All You Need',
    authors: 'Ashish Vaswani, Noam Shazeer, Niki Parmar',
    year: '2017',
    abstract: 'Proposes the Transformer encoder-decoder architecture built solely on multi-head self-attention.',
    source: 'arxiv',
    status: 'ready',
    rating: 5,
    page_count: 15,
    tags: ['transformers', 'attention', 'nlp'],
  },
  {
    id: 'preview-2',
    title: 'Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks',
    authors: 'Patrick Lewis, Ethan Perez, Aleksandra Piktus',
    year: '2020',
    abstract: 'Combines parametric seq2seq generation with a non-parametric dense Wikipedia retrieval index.',
    source: 'pdf',
    status: 'ready',
    rating: 5,
    page_count: 19,
    tags: ['rag', 'retrieval', 'grounding'],
  },
]

export default function Landing() {
  const [activeSection, setActiveSection] = useState('home')
  const [previewTab, setPreviewTab] = useState('library')
  const location = useLocation()

  useEffect(() => {
    if (location.hash) {
      const targetId = location.hash.replace('#', '')
      const el = document.getElementById(targetId)
      if (el) {
        setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60)
      }
    }
  }, [location.hash])

  useEffect(() => {
    const ids = ['home', 'features', 'about']
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            setActiveSection(entry.target.id)
          }
        })
      },
      { rootMargin: '-35% 0px -50% 0px' }
    )
    ids.forEach((id) => {
      const el = document.getElementById(id)
      if (el) observer.observe(el)
    })
    return () => observer.disconnect()
  }, [])

  const scrollToHowItWorks = () => {
    const el = document.getElementById('how-it-works')
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  return (
    <div className="min-h-screen bg-paper text-ink flex flex-col">
      <PublicNavbar activeSection={activeSection} />

      <main className="flex-1">
        {/* Hero Section */}
        <section id="home" className="relative overflow-hidden border-b border-ink/8">
          <div className="max-w-6xl mx-auto px-4 sm:px-8 pt-14 pb-16 sm:pt-20 sm:pb-24">
            <div className="max-w-3xl">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-graph-50 border border-graph-100 text-graph-600 text-xs font-mono mb-6">
                <Sparkles size={13} />
                <span>Cognee Knowledge Graph · MongoDB · Grounded Synthesis</span>
              </div>

              <h1 className="font-display text-4xl sm:text-5xl lg:text-[54px] text-ink leading-[1.1] tracking-tight">
                Your Research Papers. One Intelligent Knowledge Space.
              </h1>

              <p className="mt-5 text-base sm:text-lg text-ink/65 leading-relaxed max-w-2xl">
                Explore research papers, connect ideas across publications, ask evidence-grounded
                questions, and generate structured literature reviews with an AI-powered research assistant.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  to="/workspace"
                  className="inline-flex items-center gap-2 px-6 py-3 rounded-xl text-sm font-medium bg-graph-500 text-white hover:bg-graph-600 transition-colors shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-graph-500"
                >
                  Start Researching <ArrowRight size={16} />
                </Link>
                <button
                  type="button"
                  onClick={scrollToHowItWorks}
                  className="inline-flex items-center gap-2 px-5 py-3 rounded-xl text-sm font-medium bg-white border border-ink/12 text-ink/80 hover:border-graph-400 hover:text-ink transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-graph-500"
                >
                  How It Works
                </button>
                <Link
                  to="/how-to-use"
                  className="inline-flex items-center gap-1.5 px-4 py-3 text-sm font-medium text-graph-600 hover:underline"
                >
                  Interactive Guide
                </Link>
              </div>
            </div>

            {/* Product Preview reusing real UI components */}
            <div className="mt-14">
              <Card className="overflow-hidden border-ink/10 shadow-lg">
                <div className="bg-ink text-paper px-4 sm:px-6 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="flex items-center gap-2 text-xs font-mono text-white/70">
                    <span className="w-2.5 h-2.5 rounded-full bg-moss-400" />
                    <span>Workspace Preview · Interactive Component Demo</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Workspace preview tabs">
                    {[
                      { id: 'library', label: 'Research Library' },
                      { id: 'chat', label: 'Grounded Chat (SSE)' },
                      { id: 'review', label: 'Literature Review' },
                    ].map((tab) => (
                      <button
                        key={tab.id}
                        type="button"
                        role="tab"
                        aria-selected={previewTab === tab.id}
                        onClick={() => setPreviewTab(tab.id)}
                        className={`px-3 py-1 rounded-lg text-xs font-mono transition-colors ${
                          previewTab === tab.id
                            ? 'bg-graph-500 text-white'
                            : 'text-white/60 hover:text-white hover:bg-white/10'
                        }`}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="p-5 sm:p-7 bg-paper/70">
                  {previewTab === 'library' && (
                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="text-xs font-mono uppercase text-graph-600">MongoDB + Cognee Memory</p>
                          <p className="text-sm text-ink/60">
                            Papers are chunked by page, enriched with metadata, and indexed in the knowledge graph.
                          </p>
                        </div>
                        <Link
                          to="/workspace"
                          className="text-xs font-medium text-graph-600 hover:underline inline-flex items-center gap-1"
                        >
                          Open live library <ArrowRight size={13} />
                        </Link>
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {SAMPLE_PREVIEW_PAPERS.map((paper) => (
                          <PaperCard
                            key={paper.id}
                            paper={paper}
                            onDelete={() => {}}
                            onRate={() => {}}
                            onClick={() => {}}
                          />
                        ))}
                      </div>
                    </div>
                  )}

                  {previewTab === 'chat' && (
                    <div className="space-y-4 max-w-3xl">
                      <div className="flex justify-end">
                        <div className="bg-graph-500 text-white rounded-2xl px-4 py-2.5 text-sm max-w-md">
                          Compare how Attention Is All You Need and RAG handle external knowledge and complexity.
                        </div>
                      </div>
                      <div className="bg-white border border-ink/8 rounded-2xl p-4 shadow-sm space-y-3">
                        <p className="text-sm text-ink/85 leading-relaxed">
                          The Transformer relies solely on multi-head self-attention, incurring{' '}
                          <span className="font-mono text-xs bg-paper px-1.5 py-0.5 rounded">O(n²·d)</span>{' '}
                          complexity per layer with parametric weights [1]. In contrast, RAG couples a parametric
                          BART-Large generator with a non-parametric dense Wikipedia index via DPR, allowing knowledge
                          updates without full retraining [2].
                        </p>
                        <div className="pt-2.5 border-t border-ink/8 flex flex-wrap gap-1.5">
                          <Badge tone="graph">
                            <BookOpen size={11} className="mr-1" /> [1] Attention Is All You Need · p.8
                          </Badge>
                          <Badge tone="graph">
                            <BookOpen size={11} className="mr-1" /> [2] Retrieval-Augmented Generation · p.1
                          </Badge>
                        </div>
                      </div>
                    </div>
                  )}

                  {previewTab === 'review' && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      <Card className="p-5">
                        <Badge tone="moss" className="mb-2">2. Methodology Landscape</Badge>
                        <p className="text-sm text-ink/75 leading-relaxed">
                          Across the corpus, architectures cluster into pure attention encoders/decoders [1] and
                          hybrid retrieval-augmented pipelines pairing dense bi-encoders with sequence-to-sequence
                          generators [2].
                        </p>
                      </Card>
                      <Card className="p-5">
                        <Badge tone="graph" className="mb-2">6. Research Gaps & Future Directions</Badge>
                        <p className="text-sm text-ink/75 leading-relaxed">
                          Key open directions include scaling context windows beyond quadratic attention bottlenecks [1]
                          and supporting multi-hop iterative retrieval across dynamic indices [2].
                        </p>
                      </Card>
                    </div>
                  )}
                </div>
              </Card>
            </div>
          </div>
        </section>

        {/* Features Section */}
        <section id="features" className="py-16 sm:py-24 border-b border-ink/8 bg-white">
          <div className="max-w-6xl mx-auto px-4 sm:px-8">
            <div className="max-w-2xl mb-12">
              <p className="text-xs font-mono uppercase tracking-wide text-graph-600 mb-2">Core Capabilities</p>
              <h2 className="font-display text-3xl sm:text-4xl text-ink">
                Engineered for rigorous academic synthesis
              </h2>
              <p className="mt-3 text-ink/60 text-sm sm:text-base leading-relaxed">
                Every workflow in ResearchMind prioritizes traceable evidence, non-blocking execution,
                and structured cross-paper reasoning.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              {FEATURES.map(({ icon: Icon, title, description }) => (
                <Card key={title} className="p-6 hover:border-graph-200 hover:shadow-md transition-all">
                  <div className="w-10 h-10 rounded-xl bg-graph-50 text-graph-600 flex items-center justify-center mb-4">
                    <Icon size={20} />
                  </div>
                  <h3 className="font-display text-lg text-ink mb-2">{title}</h3>
                  <p className="text-sm text-ink/65 leading-relaxed">{description}</p>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* How It Works Section */}
        <section id="how-it-works" className="py-16 sm:py-24 border-b border-ink/8">
          <div className="max-w-6xl mx-auto px-4 sm:px-8">
            <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-12">
              <div className="max-w-xl">
                <p className="text-xs font-mono uppercase tracking-wide text-graph-600 mb-2">Workflow</p>
                <h2 className="font-display text-3xl sm:text-4xl text-ink">From raw PDFs to cited synthesis</h2>
              </div>
              <Link
                to="/how-to-use"
                className="inline-flex items-center gap-1.5 text-sm font-medium text-graph-600 hover:underline self-start sm:self-auto"
              >
                Explore 6-step interactive guide <ArrowRight size={15} />
              </Link>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {WORKFLOW_STEPS.map((item) => (
                <Card key={item.step} className="p-6 flex flex-col justify-between">
                  <div>
                    <span className="font-mono text-xs font-semibold text-graph-600 bg-graph-50 px-2.5 py-1 rounded-md">
                      Step {item.step}
                    </span>
                    <h3 className="font-display text-lg text-ink mt-4 mb-2">{item.title}</h3>
                    <p className="text-sm text-ink/65 leading-relaxed">{item.description}</p>
                  </div>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* About Section */}
        <section id="about" className="py-16 sm:py-24 border-b border-ink/8 bg-white">
          <div className="max-w-6xl mx-auto px-4 sm:px-8 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            <div className="lg:col-span-7">
              <p className="text-xs font-mono uppercase tracking-wide text-graph-600 mb-2">About ResearchMind</p>
              <h2 className="font-display text-3xl sm:text-4xl text-ink mb-4">
                Built to turn isolated papers into cumulative research memory
              </h2>
              <p className="text-sm sm:text-base text-ink/65 leading-relaxed mb-4">
                Reading academic literature across dozens of PDFs makes it difficult to compare methodologies,
                spot recurring limitations, or verify which paper actually reported a specific metric.
                Generic chat tools lose session context and fabricate citations.
              </p>
              <p className="text-sm sm:text-base text-ink/65 leading-relaxed">
                ResearchMind combines persistent MongoDB document/chunk storage with Cognee&apos;s knowledge
                graph and a verification-first synthesis pipeline—helping researchers move from paper collection
                to literature review drafts grounded in inspectable evidence.
              </p>
            </div>

            <div className="lg:col-span-5">
              <Card className="p-6 bg-paper space-y-3.5">
                <p className="text-xs font-mono uppercase text-ink/50">Architectural Principles</p>
                {[
                  'Non-blocking background ingestion with real-time job progress',
                  'Separation of retrieval, evidence verification, and generation',
                  'Explicit abstention when library evidence is insufficient',
                  'Clickable page-level citations and Paper Inspector modal',
                ].map((point) => (
                  <div key={point} className="flex items-start gap-2.5 text-sm text-ink/80">
                    <CheckCircle2 size={16} className="text-moss-500 shrink-0 mt-0.5" />
                    <span>{point}</span>
                  </div>
                ))}
              </Card>
            </div>
          </div>
        </section>

        {/* Final CTA */}
        <section className="py-16 sm:py-20">
          <div className="max-w-4xl mx-auto px-4 sm:px-8 text-center">
            <h2 className="font-display text-3xl sm:text-4xl text-ink mb-4">
              Ready to build your living literature workspace?
            </h2>
            <p className="text-sm sm:text-base text-ink/60 max-w-xl mx-auto mb-8">
              Jump straight into the workspace to ingest your first arXiv paper or walk through the interactive
              onboarding guide step by step.
            </p>
            <div className="flex flex-wrap justify-center gap-3">
              <Link
                to="/workspace"
                className="inline-flex items-center gap-2 px-6 py-3 rounded-xl text-sm font-medium bg-graph-500 text-white hover:bg-graph-600 transition-colors"
              >
                Start Researching <ArrowRight size={16} />
              </Link>
              <Link
                to="/how-to-use"
                className="inline-flex items-center gap-2 px-5 py-3 rounded-xl text-sm font-medium bg-white border border-ink/12 text-ink/80 hover:border-graph-400 transition-colors"
              >
                Open How to Use Guide
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-ink/8 bg-ink text-paper py-10">
        <div className="max-w-6xl mx-auto px-4 sm:px-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-6">
          <div>
            <p className="font-display text-lg">ResearchMind</p>
            <p className="text-xs text-white/50 font-mono mt-1">
              Living Literature Review Agent · MongoDB + Cognee + Grounded Synthesis
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-5 text-sm text-white/75">
            <Link to="/workspace" className="hover:text-white transition-colors">Workspace</Link>
            <Link to="/query" className="hover:text-white transition-colors">Ask Research</Link>
            <Link to="/review" className="hover:text-white transition-colors">Generate Review</Link>
            <Link to="/how-to-use" className="hover:text-white transition-colors">How to Use</Link>
            <a
              href="https://github.com/Kkt04/ResearchMind"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 hover:text-white transition-colors"
            >
              <Github size={15} /> GitHub
            </a>
          </div>
        </div>
      </footer>
    </div>
  )
}
