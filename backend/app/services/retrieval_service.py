"""
Retrieval & Grounding Service — Separates retrieval and citation verification from LLM synthesis.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from app.core.cognee_client import recall_papers
from app.db.repositories import PaperRepository

logger = logging.getLogger(__name__)

STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "and", "or",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "do", "does", "did", "can", "could", "should", "would", "may", "might",
    "all", "any", "this", "that", "these", "those", "about", "across", "using",
    "used", "use", "paper", "papers", "research", "study", "studies", "tell",
    "me", "summarize", "compare", "list", "show", "give", "achieve", "achieved",
    "report", "reported", "measured", "score", "scores", "experiment", "experiments",
    "address", "affect", "identified", "explain", "describe", "evaluate", "evaluated",
    "help", "helps",
}


@dataclass
class RetrievedEvidence:
    citations: list[dict[str, Any]] = field(default_factory=list)
    cognee_snippets: list[str] = field(default_factory=list)
    paper_summaries: str = ""
    evidence_prompt_block: str = ""
    insufficient_evidence: bool = False


def _light_stem(token: str) -> str:
    if len(token) > 5 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize_query(text: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z0-9\-]{2,}", (text or "").lower())
    return [t for t in tokens if t not in STOPWORDS]


def score_text_overlap(query_tokens: list[str], text: str) -> tuple[float, int]:
    if not query_tokens or not text:
        return 0.0, 0
    lowered = text.lower()
    unique_tokens = set(query_tokens)
    hits = sum(
        1 for token in unique_tokens
        if token in lowered or _light_stem(token) in lowered
    )
    return hits / len(unique_tokens), hits


def _build_paper_metadata_text(paper: dict[str, Any]) -> str:
    parts = [
        paper.get("title") or "",
        paper.get("authors") or "",
        paper.get("abstract") or "",
        paper.get("methodology") or "",
        paper.get("dataset") or "",
        paper.get("key_findings") or "",
        paper.get("limitations") or "",
        paper.get("research_gaps") or "",
        " ".join(paper.get("tags") or []),
    ]
    return " ".join(parts)


async def retrieve_evidence(
    query: str,
    paper_ids: Optional[list[str]] = None,
    mode: str = "full",
    top_k_chunks: int = 8,
    paper_repo: Optional[PaperRepository] = None,
) -> RetrievedEvidence:
    """
    Stage 1 (Retrieval) & Stage 2 (Evidence Verification):
    - Queries Cognee knowledge graph for graph/insight context.
    - Scores paper metadata & page-level chunks stored in MongoDB.
    - Returns traceable citations and flags insufficient evidence when no meaningful support exists.
    """
    repo = paper_repo or PaperRepository()
    papers = await repo.get_many_for_context(paper_ids=paper_ids, limit=50)

    if not papers:
        return RetrievedEvidence(
            citations=[],
            cognee_snippets=[],
            paper_summaries="No ingested papers are available in the library.",
            evidence_prompt_block="NO_PAPERS_AVAILABLE",
            insufficient_evidence=True,
        )

    mode_prefix = {
        "gaps": "research gaps limitations future work",
        "methods": "methodology models algorithms architecture",
        "datasets": "datasets corpora benchmarks evaluation",
        "findings": "key findings results accuracy performance",
        "full": "",
    }.get(mode, "")
    enriched_query = f"{mode_prefix} {query}".strip()
    query_tokens = tokenize_query(enriched_query)
    unique_q_count = len(set(query_tokens))

    cognee_snippets = await recall_papers(enriched_query, paper_ids=paper_ids)

    # Tuple: (rank_score, raw_relevance, max_hits, paper, chunk)
    scored_candidates: list[tuple[float, float, int, dict[str, Any], Optional[dict[str, Any]]]] = []
    for paper in papers:
        meta_text = _build_paper_metadata_text(paper)
        meta_score, meta_hits = score_text_overlap(query_tokens, meta_text)
        rating_boost = ((paper.get("rating") or 3) - 3) * 0.02

        chunks = paper.get("chunks") or []
        if chunks:
            best_chunk_score = -1.0
            best_chunk = None
            for chunk in chunks:
                c_text = chunk.get("text", "")
                c_score, c_hits = score_text_overlap(query_tokens, c_text)
                _, combined_hits = score_text_overlap(query_tokens, f"{meta_text} {c_text}")
                raw_rel = (0.65 * c_score) + (0.35 * meta_score)
                rank_score = raw_rel + rating_boost
                if combined_hits > 0:
                    scored_candidates.append((rank_score, raw_rel, max(c_hits, meta_hits, combined_hits), paper, chunk))
                if rank_score > best_chunk_score:
                    best_chunk_score = rank_score
                    best_chunk = chunk
            if not query_tokens and best_chunk is not None:
                scored_candidates.append((0.2 + rating_boost, 0.2, 0, paper, best_chunk))
        elif meta_hits > 0 or not query_tokens:
            raw_rel = max(0.2, meta_score) if not query_tokens else meta_score
            scored_candidates.append((raw_rel + rating_boost, raw_rel, meta_hits, paper, None))

    scored_candidates.sort(key=lambda item: item[0], reverse=True)

    top_raw = scored_candidates[0][1] if scored_candidates else 0.0
    top_hits = scored_candidates[0][2] if scored_candidates else 0
    is_broad_summary = unique_q_count <= 1 or any(
        w in query.lower() for w in ("all papers", "overview", "collection", "summarize all")
    )
    has_cognee = bool(cognee_snippets)

    insufficient = False
    if not scored_candidates and not has_cognee:
        insufficient = True
    elif query_tokens and not is_broad_summary and not has_cognee:
        # Require meaningful lexical support (>= 0.25 overlap or >= 2 distinct content hits when query has >= 2 terms)
        if top_raw < 0.25 or (unique_q_count >= 3 and top_hits < 2):
            insufficient = True

    selected: list[tuple[float, dict[str, Any], Optional[dict[str, Any]]]] = []
    if not insufficient or has_cognee:
        min_keep = max(0.18, 0.50 * top_raw) if query_tokens and not is_broad_summary else 0.0
        per_paper_count: dict[str, int] = {}
        for rank_score, raw_rel, hits, paper, chunk in scored_candidates:
            if raw_rel < min_keep:
                continue
            if unique_q_count >= 3 and hits < 2 and raw_rel < 0.30:
                continue
            pid = paper["id"]
            if per_paper_count.get(pid, 0) >= 2:
                continue
            selected.append((raw_rel, paper, chunk))
            per_paper_count[pid] = per_paper_count.get(pid, 0) + 1
            if len(selected) >= top_k_chunks:
                break

    if not selected and not has_cognee:
        insufficient = True

    citations: list[dict[str, Any]] = []
    evidence_lines: list[str] = []

    for idx, (score, paper, chunk) in enumerate(selected, 1):
        excerpt = (
            (chunk.get("text") or "")[:360]
            if chunk
            else (paper.get("abstract") or paper.get("key_findings") or "")[:360]
        )
        page_num = chunk.get("page_number") if chunk else 1
        section = chunk.get("section") if chunk else "Abstract / Metadata"

        citation = {
            "paper_id": paper["id"],
            "title": paper.get("title", "Unknown"),
            "authors": paper.get("authors"),
            "year": paper.get("year"),
            "page_number": page_num,
            "section": section,
            "excerpt": excerpt.strip(),
            "source_url": paper.get("source_url"),
            "relevance_score": round(max(0.0, min(1.0, score)), 3),
        }
        citations.append(citation)

        evidence_lines.append(
            f"[{idx}] Title: {citation['title']} | Authors: {citation['authors'] or 'Unknown'} "
            f"| Year: {citation['year'] or 'N/A'} | Page: {page_num} | Section: {section}\n"
            f"Metadata: Methodology={paper.get('methodology') or 'N/A'}; "
            f"Dataset={paper.get('dataset') or 'N/A'}; Findings={paper.get('key_findings') or 'N/A'}; "
            f"Limitations={paper.get('limitations') or 'N/A'}; Gaps={paper.get('research_gaps') or 'N/A'}\n"
            f"Excerpt: {excerpt.strip()}"
        )

    summary_lines = []
    for p in papers[:15]:
        summary_lines.append(
            f"- {p.get('title', 'Unknown')} ({p.get('year', 'N/A')}) "
            f"[rating={p.get('rating') or 'unrated'}]: "
            f"methodology={p.get('methodology') or 'N/A'}, dataset={p.get('dataset') or 'N/A'}"
        )

    evidence_block_parts = []
    if cognee_snippets:
        evidence_block_parts.append(
            "COGNEE KNOWLEDGE GRAPH INSIGHTS:\n" + "\n---\n".join(cognee_snippets[:5])
        )
    if evidence_lines:
        evidence_block_parts.append("VERIFIED PAPER EXCERPTS:\n" + "\n\n".join(evidence_lines))
    else:
        evidence_block_parts.append("VERIFIED PAPER EXCERPTS:\nNone matched the query terms.")

    return RetrievedEvidence(
        citations=citations,
        cognee_snippets=cognee_snippets,
        paper_summaries="\n".join(summary_lines),
        evidence_prompt_block="\n\n".join(evidence_block_parts),
        insufficient_evidence=insufficient,
    )


def verify_citations_against_answer(
    answer: str,
    retrieved_citations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Filter retrieved citations down to those plausibly referenced in the answer
    (by [n], title substring, or author surname), preserving retrieved order as fallback
    only when the model synthesized without explicit brackets.
    Never returns citations outside `retrieved_citations`.
    """
    if not retrieved_citations:
        return []

    lowered_answer = (answer or "").lower()
    matched: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, Optional[int]]] = set()

    for idx, cit in enumerate(retrieved_citations, 1):
        title = (cit.get("title") or "").lower()
        title_words = [w for w in re.findall(r"[a-z0-9]{4,}", title) if w not in STOPWORDS][:4]
        author_tokens = [
            w for w in re.findall(r"[a-z]{3,}", (cit.get("authors") or "").lower())
        ][:2]

        referenced = (
            f"[{idx}]" in answer
            or (len(title) >= 6 and title in lowered_answer)
            or (len(title_words) >= 2 and all(w in lowered_answer for w in title_words[:2]))
            or any(a in lowered_answer for a in author_tokens)
        )
        if referenced:
            key = (cit["paper_id"], cit.get("page_number"))
            if key not in seen_keys:
                matched.append(cit)
                seen_keys.add(key)

    return matched if matched else retrieved_citations[:3]
