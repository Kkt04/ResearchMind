import { Star, Trash2, ExternalLink, Loader2 } from 'lucide-react'
import Card from '../ui/Card.jsx'
import Badge from '../ui/Badge.jsx'

export default function PaperCard({ paper, onDelete, onRate, onClick }) {
  const statusTone =
    paper.status === 'ready' ? 'moss' : paper.status === 'failed' ? 'rust' : 'graph'
  const isBusy = paper.status === 'processing' || paper.status === 'pending'

  return (
    <Card
      className="p-5 hover:shadow-md hover:border-graph-200 transition-all cursor-pointer group float-up flex flex-col justify-between"
      onClick={onClick}
    >
      <div>
        <div className="flex items-start justify-between gap-2 mb-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone={statusTone}>
              {isBusy && <Loader2 size={11} className="animate-spin mr-1" />}
              {paper.status}
            </Badge>
            <Badge tone="neutral">{paper.source}</Badge>
          </div>
          <button
            onClick={(e) => { e.stopPropagation(); onDelete(paper) }}
            className="opacity-70 lg:opacity-0 lg:group-hover:opacity-100 text-ink/35 hover:text-rust-500 transition-all p-1"
            title="Remove from library and knowledge graph"
            aria-label={`Delete ${paper.title}`}
          >
            <Trash2 size={15} />
          </button>
        </div>

        <h3 className="font-display text-base text-ink leading-snug mb-1.5 line-clamp-2">
          {paper.title}
        </h3>

        {paper.authors && (
          <p className="text-xs text-ink/45 mb-2.5 font-mono truncate">
            {paper.authors} {paper.year && `· ${paper.year}`}
          </p>
        )}

        {paper.status === 'failed' && paper.error ? (
          <p className="text-xs text-rust-500 bg-rust-400/5 px-2.5 py-1.5 rounded-lg mb-3 line-clamp-2">
            {paper.error}
          </p>
        ) : paper.abstract ? (
          <p className="text-sm text-ink/60 line-clamp-2 mb-3 leading-relaxed">
            {paper.abstract}
          </p>
        ) : null}

        {paper.tags?.length > 0 && (
          <div className="flex flex-wrap gap-1 mb-3">
            {paper.tags.slice(0, 3).map((tag) => (
              <span key={tag} className="text-[10px] font-mono px-2 py-0.5 rounded bg-ink/5 text-ink/55">
                #{tag}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between pt-3 border-t border-ink/5">
        <div className="flex items-center gap-0.5">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              onClick={(e) => { e.stopPropagation(); onRate(paper, n) }}
              className="transition-colors p-0.5"
              title={`Rate ${n}/5`}
            >
              <Star size={13} className={n <= (paper.rating || 0) ? 'fill-graph-500 text-graph-500' : 'text-ink/15'} />
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          {paper.page_count > 0 && (
            <span className="text-[11px] font-mono text-ink/35">{paper.page_count}p</span>
          )}
          {paper.source_url && (
            <a
              href={paper.source_url}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="text-ink/35 hover:text-graph-500 transition-colors"
              title="Open external link"
            >
              <ExternalLink size={13} />
            </a>
          )}
        </div>
      </div>
    </Card>
  )
}
