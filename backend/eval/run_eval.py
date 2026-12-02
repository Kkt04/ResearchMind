"""
Reproducible AI Evaluation Pipeline for ResearchMind.

Usage:
    python -m eval.run_eval               # Offline deterministic synthesis mode (no external LLM keys needed)
    python -m eval.run_eval --live        # Live LLM synthesis mode (uses configured ANTHROPIC_API_KEY / GROQ_API_KEY)
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.core.llm_client import LLMError, llm_client
from app.services.query_service import QUERY_SYSTEM_PROMPT, _build_synthesis_prompt
from app.services.retrieval_service import (
    RetrievedEvidence,
    retrieve_evidence,
    tokenize_query,
    verify_citations_against_answer,
)

EVAL_DIR = Path(__file__).resolve().parent


class InMemoryEvalPaperRepository:
    """Isolated in-memory repository over corpus.json so evaluation never touches production MongoDB."""

    def __init__(self, papers: list[dict[str, Any]]) -> None:
        self._papers = papers

    async def get_many_for_context(
        self,
        paper_ids: Optional[list[str]] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if paper_ids:
            return [p for p in self._papers if p["id"] in paper_ids][:limit]
        return self._papers[:limit]


def _deterministic_grounded_synthesizer(question: str, evidence: RetrievedEvidence) -> str:
    """
    Deterministic extractive synthesizer used when --live is not passed or no API key is configured.
    Produces grounded answers directly from retrieved excerpts and strictly abstains when insufficient.
    """
    if evidence.insufficient_evidence or not evidence.citations:
        return (
            "Insufficient evidence in your current paper library to answer this reliably. "
            "No ingested paper matches the requested concepts."
        )

    q_tokens = set(tokenize_query(question))
    lines: list[str] = []
    for idx, cit in enumerate(evidence.citations[:4], 1):
        paper_excerpt = cit.get("excerpt", "")
        # Also match paper metadata lines in evidence block
        lines.append(
            f"[{idx}] According to {cit['title']} ({cit.get('year') or 'N/A'}, p. {cit.get('page_number') or 1}): "
            f"{paper_excerpt}"
        )
    # Include relevant metadata block from prompt if tokens match metadata fields
    for block in evidence.evidence_prompt_block.split("\n\n"):
        if "Metadata:" in block:
            for line in block.splitlines():
                if line.startswith("Metadata:") and any(t in line.lower() for t in q_tokens):
                    lines.append(line)
    return "\n".join(lines)


async def evaluate_question(
    item: dict[str, Any],
    repo: InMemoryEvalPaperRepository,
    live_llm: bool,
) -> dict[str, Any]:
    question = item["question"]
    expected_ids = set(item["expected_paper_ids"])
    expected_keywords = [k.lower() for k in item["expected_keywords"]]
    unanswerable = bool(item["unanswerable"])

    evidence = await retrieve_evidence(
        query=question,
        mode="full",
        top_k_chunks=6,
        paper_repo=repo,  # type: ignore[arg-type]
    )

    retrieved_ids = {c["paper_id"] for c in evidence.citations}
    if unanswerable:
        retrieval_recall = 1.0 if evidence.insufficient_evidence else 0.0
        retrieval_precision = 1.0 if evidence.insufficient_evidence else 0.0
    else:
        hits = len(expected_ids & retrieved_ids)
        retrieval_recall = hits / max(1, len(expected_ids))
        retrieval_precision = hits / max(1, len(retrieved_ids))

    # Synthesis step
    if live_llm:
        if evidence.insufficient_evidence and not evidence.citations:
            answer = "Insufficient evidence in your current paper library to answer this reliably."
        else:
            prompt = _build_synthesis_prompt(question, evidence, "full")
            try:
                res = await llm_client.complete(
                    system_prompt=QUERY_SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=900,
                    temperature=0.1,
                )
                answer = res.text
            except LLMError:
                answer = _deterministic_grounded_synthesizer(question, evidence)
    else:
        answer = _deterministic_grounded_synthesizer(question, evidence)

    verified_citations = (
        [] if evidence.insufficient_evidence else verify_citations_against_answer(answer, evidence.citations)
    )
    cited_ids = {c["paper_id"] for c in verified_citations}

    # Check fabricated citations (any citation outside retrieved set)
    fabricated_citations = len(cited_ids - retrieved_ids)
    if unanswerable:
        citation_correctness = 1.0 if not cited_ids else 0.0
    else:
        citation_hits = len(expected_ids & cited_ids)
        citation_correctness = citation_hits / max(1, len(expected_ids))

    # Answer relevance & abstention accuracy
    lowered_answer = answer.lower()
    abstained = any(
        phrase in lowered_answer
        for phrase in ("insufficient evidence", "does not contain", "not enough information", "no ingested paper")
    )

    if unanswerable:
        answer_relevance = 1.0 if abstained else 0.0
        groundedness = 1.0 if abstained else 0.0
        hallucinated = not abstained or fabricated_citations > 0
    else:
        kw_hits = sum(1 for kw in expected_keywords if kw in lowered_answer)
        answer_relevance = kw_hits / max(1, len(expected_keywords))
        # Groundedness: fraction of answer content tokens present in retrieved evidence text
        evidence_corpus = (evidence.evidence_prompt_block + " " + evidence.paper_summaries).lower()
        answer_tokens = [t for t in tokenize_query(answer) if len(t) >= 4]
        if answer_tokens:
            supported_tokens = sum(1 for t in answer_tokens if t in evidence_corpus)
            groundedness = supported_tokens / len(answer_tokens)
        else:
            groundedness = 0.0
        hallucinated = fabricated_citations > 0 or (abstained and len(expected_ids) > 0)

    return {
        "id": item["id"],
        "category": item["category"],
        "question": question,
        "unanswerable": unanswerable,
        "expected_paper_ids": sorted(expected_ids),
        "retrieved_paper_ids": sorted(retrieved_ids),
        "cited_paper_ids": sorted(cited_ids),
        "insufficient_evidence_flagged": evidence.insufficient_evidence,
        "abstained": abstained,
        "metrics": {
            "retrieval_recall": round(retrieval_recall, 4),
            "retrieval_precision": round(retrieval_precision, 4),
            "citation_correctness": round(citation_correctness, 4),
            "answer_relevance": round(answer_relevance, 4),
            "groundedness": round(groundedness, 4),
            "fabricated_citations": fabricated_citations,
            "hallucinated": hallucinated,
        },
        "answer_preview": answer[:320],
    }


async def run_evaluation(live_llm: bool = False) -> dict[str, Any]:
    corpus = json.loads((EVAL_DIR / "corpus.json").read_text(encoding="utf-8"))
    questions = json.loads((EVAL_DIR / "questions.json").read_text(encoding="utf-8"))

    repo = InMemoryEvalPaperRepository(corpus)
    per_question: list[dict[str, Any]] = []
    for item in questions:
        res = await evaluate_question(item, repo, live_llm=live_llm)
        per_question.append(res)

    n = len(per_question)
    answerable = [r for r in per_question if not r["unanswerable"]]
    unanswerable = [r for r in per_question if r["unanswerable"]]

    avg = lambda rows, key: round(sum(r["metrics"][key] for r in rows) / max(1, len(rows)), 4)
    hallucination_count = sum(1 for r in per_question if r["metrics"]["hallucinated"])
    unanswerable_abstained = sum(1 for r in unanswerable if r["abstained"])

    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "mode": "live_llm" if live_llm else "offline_deterministic_grounded",
        "llm_provider": llm_client.active_provider() if live_llm else "none (offline)",
        "total_questions": n,
        "answerable_questions": len(answerable),
        "unanswerable_trap_questions": len(unanswerable),
        "aggregate_metrics": {
            "retrieval_recall": avg(per_question, "retrieval_recall"),
            "retrieval_precision": avg(per_question, "retrieval_precision"),
            "answerable_retrieval_recall": avg(answerable, "retrieval_recall"),
            "citation_correctness": avg(per_question, "citation_correctness"),
            "answer_relevance": avg(per_question, "answer_relevance"),
            "groundedness_token_support": avg(per_question, "groundedness"),
            "unanswerable_abstention_rate": round(unanswerable_abstained / max(1, len(unanswerable)), 4),
            "hallucination_rate": round(hallucination_count / max(1, n), 4),
            "fabricated_citation_count": sum(r["metrics"]["fabricated_citations"] for r in per_question),
        },
        "results": per_question,
    }

    (EVAL_DIR / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    _write_markdown_report(summary)
    return summary


def _write_markdown_report(summary: dict[str, Any]) -> None:
    m = summary["aggregate_metrics"]
    lines = [
        "# ResearchMind AI Evaluation Report",
        "",
        f"- **Run Timestamp**: `{summary['run_at']}`",
        f"- **Evaluation Mode**: `{summary['mode']}`",
        f"- **Dataset Size**: `{summary['total_questions']}` questions "
        f"({summary['answerable_questions']} answerable + {summary['unanswerable_trap_questions']} out-of-corpus traps)",
        "",
        "## Aggregate Metrics",
        "",
        "| Metric | Score |",
        "| --- | --- |",
        f"| Retrieval Recall (overall) | `{m['retrieval_recall']:.2%}` |",
        f"| Retrieval Recall (answerable) | `{m['answerable_retrieval_recall']:.2%}` |",
        f"| Retrieval Precision (overall) | `{m['retrieval_precision']:.2%}` |",
        f"| Citation Correctness | `{m['citation_correctness']:.2%}` |",
        f"| Answer Relevance | `{m['answer_relevance']:.2%}` |",
        f"| Groundedness (token support) | `{m['groundedness_token_support']:.2%}` |",
        f"| Unanswerable Abstention Rate | `{m['unanswerable_abstention_rate']:.2%}` |",
        f"| Hallucination Rate | `{m['hallucination_rate']:.2%}` |",
        f"| Fabricated Citations | `{m['fabricated_citation_count']}` |",
        "",
        "## Per-Question Breakdown",
        "",
        "| ID | Category | Retrieval Recall | Citation Correctness | Relevance | Groundedness | Hallucinated |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in summary["results"]:
        rm = r["metrics"]
        lines.append(
            f"| {r['id']} | {r['category']} | {rm['retrieval_recall']:.2f} | "
            f"{rm['citation_correctness']:.2f} | {rm['answer_relevance']:.2f} | "
            f"{rm['groundedness']:.2f} | {'Yes' if rm['hallucinated'] else 'No'} |"
        )
    (EVAL_DIR / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ResearchMind AI evaluation suite.")
    parser.add_argument("--live", action="store_true", help="Call configured live LLM API instead of offline synthesis.")
    args = parser.parse_args()

    live = args.live
    if live and not (settings.anthropic_api_key or settings.groq_api_key):
        print("No LLM API key configured; falling back to offline deterministic evaluation mode.")
        live = False

    summary = asyncio.run(run_evaluation(live_llm=live))
    print(json.dumps(summary["aggregate_metrics"], indent=2))


if __name__ == "__main__":
    main()
