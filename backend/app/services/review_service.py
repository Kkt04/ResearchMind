"""
Review Service — Grounded structured literature review synthesis with SSE streaming & MongoDB persistence.
"""

import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

from app.core.cognee_client import recall_for_review
from app.core.llm_client import LLMError, llm_client
from app.db.repositories import PaperRepository, ReviewRepository

logger = logging.getLogger(__name__)

REVIEW_SYSTEM_PROMPT = """You are an expert academic writer specializing in rigorous literature reviews.
You will be given verified paper summaries and knowledge graph insights.

Write a structured academic literature review with these 7 sections:
## 1. Introduction & Scope
## 2. Methodology Landscape
## 3. Datasets & Evaluation Benchmarks
## 4. Key Findings & Comparative Analysis
## 5. Common Limitations & Challenges
## 6. Research Gaps & Future Directions
## 7. Conclusion

Rules:
- Synthesize ONLY from the provided papers and knowledge graph insights; never invent citations or metrics.
- Cite papers using bracketed numbers [1], [2] and/or (Author, Year) matching the provided paper list.
- Group related approaches together rather than summarizing papers sequentially in isolation.
- Highlight patterns, contradictions, and trade-offs across papers.
- Give stronger weight to papers with higher user credibility ratings."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _build_papers_context(papers: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    sorted_papers = sorted(papers, key=lambda p: p.get("rating") or 0, reverse=True)
    lines: list[str] = [f"TOTAL PAPERS: {len(sorted_papers)}\n"]
    citations: list[dict[str, Any]] = []

    for idx, p in enumerate(sorted_papers, 1):
        excerpt = (p.get("abstract") or p.get("key_findings") or p.get("content_preview") or "")[:320]
        citations.append(
            {
                "paper_id": p["id"],
                "title": p.get("title", "Unknown"),
                "authors": p.get("authors"),
                "year": p.get("year"),
                "page_number": 1,
                "section": "Summary",
                "excerpt": excerpt.strip(),
                "source_url": p.get("source_url"),
                "relevance_score": 1.0,
            }
        )
        lines.append(
            f"[{idx}] {p.get('title', 'Unknown')}\n"
            f"Authors: {p.get('authors') or 'Unknown'} | Year: {p.get('year') or 'N/A'}\n"
            f"Abstract: {(p.get('abstract') or 'Not available')[:400]}\n"
            f"Methodology: {p.get('methodology') or 'Not specified'}\n"
            f"Dataset: {p.get('dataset') or 'Not specified'}\n"
            f"Key Findings: {p.get('key_findings') or 'Not specified'}\n"
            f"Limitations: {p.get('limitations') or 'Not specified'}\n"
            f"Research Gaps: {p.get('research_gaps') or 'Not specified'}\n"
            f"User Rating: {p.get('rating') or 'Unrated'}/5\n"
            f"User Feedback: {p.get('feedback') or 'None'}"
        )

    return "\n\n".join(lines), citations


def parse_sections(raw_text: str) -> list[dict[str, str]]:
    sections: list[dict[str, str]] = []
    normalized = "\n" + (raw_text or "").strip()
    parts = re.split(r"\n##\s+", normalized)
    for part in parts:
        part = part.strip()
        if not part:
            continue
        lines = part.split("\n", 1)
        heading = lines[0].strip().lstrip("#").strip()
        content = lines[1].strip() if len(lines) > 1 else ""
        if heading and content:
            sections.append({"heading": heading, "content": content})
    if not sections and raw_text.strip():
        sections = [{"heading": "Literature Review", "content": raw_text.strip()}]
    return sections


def _fallback_review_sections(papers_summary: str) -> list[dict[str, str]]:
    return [
        {
            "heading": "1. Overview (LLM Unavailable)",
            "content": (
                "An automated fallback summary was generated from your ingested papers because "
                "the LLM provider could not be reached. Verify your API key configuration to enable full synthesis."
            ),
        },
        {
            "heading": "2. Paper Collection Summary",
            "content": papers_summary[:3500],
        },
    ]


def _build_review_prompt(title: str, focus_area: str, memory_snippets: list[str], papers_summary: str, paper_count: int) -> str:
    focus_note = f"Focus Area: {focus_area}\n" if focus_area else ""
    kg_text = "\n---\n".join(memory_snippets[:5]) if memory_snippets else "Not available (using MongoDB metadata)"
    return (
        f'Generate a comprehensive literature review titled: "{title}"\n'
        f"{focus_note}"
        f"Number of papers to synthesize: {paper_count}\n\n"
        f"COGNEE KNOWLEDGE GRAPH INSIGHTS:\n{kg_text[:3500]}\n\n"
        f"VERIFIED PAPER SUMMARIES:\n{papers_summary[:8000]}\n\n"
        "Format your output using `## Heading` for each of the 7 sections."
    )


async def generate_literature_review(
    title: str = "Literature Review",
    focus_area: str = "",
    paper_ids: Optional[list[str]] = None,
    paper_repo: Optional[PaperRepository] = None,
    review_repo: Optional[ReviewRepository] = None,
) -> dict[str, Any]:
    p_repo = paper_repo or PaperRepository()
    r_repo = review_repo or ReviewRepository()

    papers = await p_repo.get_many_for_context(paper_ids=paper_ids, limit=30)
    if not papers:
        return {
            "id": None,
            "title": title,
            "focus_area": focus_area,
            "sections": [
                {
                    "heading": "No Papers Available",
                    "content": "No ingested papers are available for review generation. Please add papers first.",
                }
            ],
            "citations": [],
            "total_papers": 0,
            "model_used": None,
            "generated_at": _now_iso(),
        }

    memory_snippets = await recall_for_review(focus_area)
    papers_summary, citations = _build_papers_context(papers)
    prompt = _build_review_prompt(title, focus_area, memory_snippets, papers_summary, len(papers))

    model_used: Optional[str] = None
    try:
        llm_res = await llm_client.complete(
            system_prompt=REVIEW_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=3500,
            temperature=0.25,
        )
        sections = parse_sections(llm_res.text)
        model_used = f"{llm_res.provider}:{llm_res.model}"
    except LLMError as exc:
        logger.warning("Review LLM fallback triggered", extra={"extra_fields": {"error": str(exc)}})
        sections = _fallback_review_sections(papers_summary)

    review_doc = {
        "id": str(uuid.uuid4()),
        "title": title,
        "focus_area": focus_area,
        "paper_ids": [p["id"] for p in papers],
        "sections": sections,
        "citations": citations,
        "total_papers": len(papers),
        "model_used": model_used,
        "generated_at": _now_iso(),
    }
    await r_repo.create(review_doc)
    return review_doc


async def stream_literature_review_events(
    title: str = "Literature Review",
    focus_area: str = "",
    paper_ids: Optional[list[str]] = None,
    paper_repo: Optional[PaperRepository] = None,
    review_repo: Optional[ReviewRepository] = None,
) -> AsyncIterator[str]:
    p_repo = paper_repo or PaperRepository()
    r_repo = review_repo or ReviewRepository()

    papers = await p_repo.get_many_for_context(paper_ids=paper_ids, limit=30)
    if not papers:
        msg = "No ingested papers are available for review generation. Please add papers first."
        yield _format_sse("meta", {"citations": [], "total_papers": 0})
        yield _format_sse("token", {"token": f"## No Papers Available\n\n{msg}"})
        yield _format_sse(
            "done",
            {
                "id": None,
                "title": title,
                "focus_area": focus_area,
                "sections": [{"heading": "No Papers Available", "content": msg}],
                "citations": [],
                "total_papers": 0,
                "generated_at": _now_iso(),
            },
        )
        return

    memory_snippets = await recall_for_review(focus_area)
    papers_summary, citations = _build_papers_context(papers)
    prompt = _build_review_prompt(title, focus_area, memory_snippets, papers_summary, len(papers))

    yield _format_sse("meta", {"citations": citations, "total_papers": len(papers)})

    chunks: list[str] = []
    model_used: Optional[str] = None
    try:
        async for token in llm_client.stream(
            system_prompt=REVIEW_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=3500,
            temperature=0.25,
        ):
            chunks.append(token)
            yield _format_sse("token", {"token": token})
        raw_text = "".join(chunks).strip()
        sections = parse_sections(raw_text)
        model_used = f"{llm_client.active_provider()}:{llm_client.active_model()}"
    except LLMError as exc:
        logger.warning("Review streaming fallback", extra={"extra_fields": {"error": str(exc)}})
        sections = _fallback_review_sections(papers_summary)
        fallback_md = "\n\n".join(f"## {s['heading']}\n\n{s['content']}" for s in sections)
        yield _format_sse("token", {"token": fallback_md})
    except Exception:
        yield _format_sse("error", {"message": "Review streaming interrupted unexpectedly."})
        return

    review_doc = {
        "id": str(uuid.uuid4()),
        "title": title,
        "focus_area": focus_area,
        "paper_ids": [p["id"] for p in papers],
        "sections": sections,
        "citations": citations,
        "total_papers": len(papers),
        "model_used": model_used,
        "generated_at": _now_iso(),
    }
    await r_repo.create(review_doc)
    yield _format_sse("done", review_doc)
