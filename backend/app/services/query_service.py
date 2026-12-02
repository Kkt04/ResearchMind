"""
Query Service — 3-stage grounded agent (Retrieve -> Verify -> Synthesize/Stream) with caching & MongoDB history.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

from app.core.cache import query_cache
from app.core.llm_client import LLMError, llm_client
from app.db.repositories import ConversationRepository, PaperRepository
from app.services.retrieval_service import (
    RetrievedEvidence,
    retrieve_evidence,
    verify_citations_against_answer,
)

logger = logging.getLogger(__name__)

QUERY_SYSTEM_PROMPT = """You are ResearchMind, a rigorous academic research assistant.

STRICT GROUNDING RULES:
1. Answer using ONLY the VERIFIED PAPER EXCERPTS and COGNEE KNOWLEDGE GRAPH INSIGHTS provided in the prompt.
2. Cite evidence inline using bracketed numbers matching the provided evidence list, e.g. [1], [2], or [Title, Year, p. X].
3. NEVER invent paper titles, authors, metrics, or citations that are not present in the provided evidence.
4. If the provided evidence does not contain enough information to answer the question reliably, explicitly state: "Insufficient evidence in your current paper library to answer this reliably." and explain what is missing.
5. Highlight cross-paper patterns, agreements, and contradictions when multiple papers are relevant."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _mode_instruction(mode: str) -> str:
    return {
        "gaps": "Focus specifically on research gaps, limitations, and open problems.",
        "methods": "Focus on methodologies, architectures, algorithms, and experimental designs.",
        "datasets": "Focus on datasets, benchmarks, sizes, and evaluation protocols.",
        "findings": "Focus on key empirical findings, quantitative metrics, and comparative results.",
        "full": "Provide a balanced, structured synthesis covering methods, findings, and limitations.",
    }.get(mode, "Provide a clear, evidence-grounded synthesis.")


def _build_synthesis_prompt(query: str, evidence: RetrievedEvidence, mode: str) -> str:
    sufficiency_note = (
        "\nNOTE: Automated retrieval detected low or missing overlap with the paper collection. "
        "Do NOT speculate; inform the user clearly if the library lacks evidence.\n"
        if evidence.insufficient_evidence
        else ""
    )
    return (
        f"Research Question: {query}\n"
        f"Analysis Focus: {_mode_instruction(mode)}\n"
        f"{sufficiency_note}\n"
        f"{evidence.evidence_prompt_block}\n\n"
        "Respond in well-structured Markdown with inline numeric citations [1], [2] mapped to the verified excerpts above."
    )


def _fallback_answer(evidence: RetrievedEvidence) -> str:
    if evidence.insufficient_evidence or not evidence.citations:
        return (
            "Insufficient evidence in your current paper library to answer this reliably, "
            "or the LLM service is currently unavailable. Please ingest relevant papers or check your API key."
        )
    lines = ["Here are the most relevant excerpts retrieved from your paper library (LLM synthesis unavailable):\n"]
    for idx, cit in enumerate(evidence.citations[:5], 1):
        lines.append(
            f"- **[{idx}] {cit['title']}** ({cit.get('year') or 'N/A'}, p. {cit.get('page_number') or 1}): "
            f"{cit.get('excerpt', '')[:260]}..."
        )
    return "\n".join(lines)


def _format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def process_query(
    query: str,
    paper_ids: Optional[list[str]] = None,
    mode: str = "full",
    paper_repo: Optional[PaperRepository] = None,
) -> dict[str, Any]:
    cache_key = query_cache.build_key(
        "query",
        {"query": query.strip().lower(), "paper_ids": sorted(paper_ids or []), "mode": mode},
    )
    cached = await query_cache.get(cache_key)
    if cached is not None:
        return {**cached, "cached": True}

    evidence = await retrieve_evidence(
        query=query,
        paper_ids=paper_ids,
        mode=mode,
        paper_repo=paper_repo,
    )

    if evidence.insufficient_evidence and not evidence.citations and not evidence.cognee_snippets:
        response = {
            "query": query,
            "answer": (
                "Insufficient evidence in your current paper library to answer this question. "
                "Please add relevant research papers first."
            ),
            "sources": [],
            "citations": [],
            "insufficient_evidence": True,
            "cached": False,
            "mode": mode,
        }
        return response

    user_prompt = _build_synthesis_prompt(query, evidence, mode)
    try:
        llm_res = await llm_client.complete(
            system_prompt=QUERY_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
            max_tokens=1500,
            temperature=0.2,
        )
        answer = llm_res.text
    except LLMError as exc:
        logger.warning("Query synthesis fallback triggered", extra={"extra_fields": {"error": str(exc)}})
        answer = _fallback_answer(evidence)

    verified_citations = verify_citations_against_answer(answer, evidence.citations)
    response = {
        "query": query,
        "answer": answer,
        "sources": [c["title"] for c in verified_citations],
        "citations": verified_citations,
        "insufficient_evidence": evidence.insufficient_evidence,
        "cached": False,
        "mode": mode,
    }
    await query_cache.set(cache_key, response)
    return response


async def stream_query_events(
    query: str,
    paper_ids: Optional[list[str]] = None,
    mode: str = "full",
    paper_repo: Optional[PaperRepository] = None,
) -> AsyncIterator[str]:
    evidence = await retrieve_evidence(
        query=query,
        paper_ids=paper_ids,
        mode=mode,
        paper_repo=paper_repo,
    )

    yield _format_sse(
        "meta",
        {
            "citations": evidence.citations,
            "insufficient_evidence": evidence.insufficient_evidence,
            "mode": mode,
        },
    )

    if evidence.insufficient_evidence and not evidence.citations and not evidence.cognee_snippets:
        msg = (
            "Insufficient evidence in your current paper library to answer this question. "
            "Please add relevant research papers first."
        )
        yield _format_sse("token", {"token": msg})
        yield _format_sse(
            "done",
            {
                "answer": msg,
                "citations": [],
                "sources": [],
                "insufficient_evidence": True,
            },
        )
        return

    user_prompt = _build_synthesis_prompt(query, evidence, mode)
    chunks: list[str] = []
    try:
        async for token in llm_client.stream(
            system_prompt=QUERY_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
            max_tokens=1500,
            temperature=0.2,
        ):
            chunks.append(token)
            yield _format_sse("token", {"token": token})
        full_answer = "".join(chunks).strip()
    except LLMError as exc:
        logger.warning("Streaming query fallback", extra={"extra_fields": {"error": str(exc)}})
        full_answer = _fallback_answer(evidence)
        yield _format_sse("token", {"token": full_answer})
    except Exception:
        yield _format_sse("error", {"message": "Streaming interrupted due to an internal error."})
        return

    verified_citations = verify_citations_against_answer(full_answer, evidence.citations)
    yield _format_sse(
        "done",
        {
            "answer": full_answer,
            "citations": verified_citations,
            "sources": [c["title"] for c in verified_citations],
            "insufficient_evidence": evidence.insufficient_evidence,
        },
    )


async def _ensure_conversation(
    conversation_id: Optional[str],
    first_message: str,
    mode: str,
    paper_ids: Optional[list[str]],
    conv_repo: ConversationRepository,
) -> str:
    if conversation_id:
        existing = await conv_repo.get_by_id(conversation_id)
        if existing:
            return conversation_id

    new_id = conversation_id or str(uuid.uuid4())
    now = _now_iso()
    title = first_message.strip()[:70] + ("..." if len(first_message.strip()) > 70 else "")
    await conv_repo.create(
        {
            "id": new_id,
            "title": title or "Research Chat",
            "mode": mode,
            "paper_ids": paper_ids,
            "messages": [],
            "created_at": now,
            "updated_at": now,
        }
    )
    return new_id


async def chat_with_memory(
    message: str,
    history: list[dict[str, Any]],
    conversation_id: Optional[str] = None,
    paper_ids: Optional[list[str]] = None,
    mode: str = "full",
    paper_repo: Optional[PaperRepository] = None,
    conv_repo: Optional[ConversationRepository] = None,
) -> dict[str, Any]:
    c_repo = conv_repo or ConversationRepository()
    evidence = await retrieve_evidence(
        query=message,
        paper_ids=paper_ids,
        mode=mode,
        paper_repo=paper_repo,
    )

    conv_id = await _ensure_conversation(conversation_id, message, mode, paper_ids, c_repo)

    system_prompt = (
        f"{QUERY_SYSTEM_PROMPT}\n\n"
        f"Analysis Focus: {_mode_instruction(mode)}\n\n"
        f"{evidence.evidence_prompt_block}"
    )

    llm_messages = [
        {"role": m["role"], "content": m["content"]}
        for m in history[-8:]
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    llm_messages.append({"role": "user", "content": message})

    if evidence.insufficient_evidence and not evidence.citations and not evidence.cognee_snippets:
        answer = (
            "Insufficient evidence in your current paper library to answer this reliably. "
            "Please ingest relevant papers into your library first."
        )
    else:
        try:
            llm_res = await llm_client.complete(
                system_prompt=system_prompt,
                messages=llm_messages,
                max_tokens=1400,
                temperature=0.2,
            )
            answer = llm_res.text
        except LLMError as exc:
            logger.warning("Chat synthesis fallback", extra={"extra_fields": {"error": str(exc)}})
            answer = _fallback_answer(evidence)

    verified_citations = verify_citations_against_answer(answer, evidence.citations)
    now = _now_iso()
    await c_repo.append_messages(
        conv_id,
        [
            {"role": "user", "content": message, "citations": [], "insufficient_evidence": False, "created_at": now},
            {
                "role": "assistant",
                "content": answer,
                "citations": verified_citations,
                "insufficient_evidence": evidence.insufficient_evidence,
                "created_at": now,
            },
        ],
    )

    return {
        "conversation_id": conv_id,
        "response": answer,
        "sources_used": [c["title"] for c in verified_citations],
        "citations": verified_citations,
        "insufficient_evidence": evidence.insufficient_evidence,
    }


async def stream_chat_events(
    message: str,
    history: list[dict[str, Any]],
    conversation_id: Optional[str] = None,
    paper_ids: Optional[list[str]] = None,
    mode: str = "full",
    paper_repo: Optional[PaperRepository] = None,
    conv_repo: Optional[ConversationRepository] = None,
) -> AsyncIterator[str]:
    c_repo = conv_repo or ConversationRepository()
    evidence = await retrieve_evidence(
        query=message,
        paper_ids=paper_ids,
        mode=mode,
        paper_repo=paper_repo,
    )
    conv_id = await _ensure_conversation(conversation_id, message, mode, paper_ids, c_repo)

    yield _format_sse(
        "meta",
        {
            "conversation_id": conv_id,
            "citations": evidence.citations,
            "insufficient_evidence": evidence.insufficient_evidence,
        },
    )

    system_prompt = (
        f"{QUERY_SYSTEM_PROMPT}\n\n"
        f"Analysis Focus: {_mode_instruction(mode)}\n\n"
        f"{evidence.evidence_prompt_block}"
    )
    llm_messages = [
        {"role": m["role"], "content": m["content"]}
        for m in history[-8:]
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    llm_messages.append({"role": "user", "content": message})

    chunks: list[str] = []
    if evidence.insufficient_evidence and not evidence.citations and not evidence.cognee_snippets:
        full_answer = (
            "Insufficient evidence in your current paper library to answer this reliably. "
            "Please ingest relevant papers into your library first."
        )
        yield _format_sse("token", {"token": full_answer})
    else:
        try:
            async for token in llm_client.stream(
                system_prompt=system_prompt,
                messages=llm_messages,
                max_tokens=1400,
                temperature=0.2,
            ):
                chunks.append(token)
                yield _format_sse("token", {"token": token})
            full_answer = "".join(chunks).strip()
        except LLMError as exc:
            logger.warning("Chat stream fallback", extra={"extra_fields": {"error": str(exc)}})
            full_answer = _fallback_answer(evidence)
            yield _format_sse("token", {"token": full_answer})
        except Exception:
            yield _format_sse("error", {"message": "Chat streaming interrupted unexpectedly."})
            return

    verified_citations = verify_citations_against_answer(full_answer, evidence.citations)
    now = _now_iso()
    await c_repo.append_messages(
        conv_id,
        [
            {"role": "user", "content": message, "citations": [], "insufficient_evidence": False, "created_at": now},
            {
                "role": "assistant",
                "content": full_answer,
                "citations": verified_citations,
                "insufficient_evidence": evidence.insufficient_evidence,
                "created_at": now,
            },
        ],
    )

    yield _format_sse(
        "done",
        {
            "conversation_id": conv_id,
            "response": full_answer,
            "citations": verified_citations,
            "sources_used": [c["title"] for c in verified_citations],
            "insufficient_evidence": evidence.insufficient_evidence,
        },
    )
