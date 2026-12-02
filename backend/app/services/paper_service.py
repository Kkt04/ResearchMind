"""
Paper Service — Async ingestion, chunking, metadata extraction, and MongoDB + Cognee orchestration.
"""

import asyncio
import io
import logging
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Optional, Tuple

import httpx
from fastapi import BackgroundTasks

from app.core.cache import query_cache
from app.core.cognee_client import forget_paper, remember_paper
from app.core.llm_client import LLMError, llm_client
from app.db.repositories import JobRepository, PaperRepository
from app.models.schemas import JobStatus, PaperMetadata, PaperSource, PaperStatus

logger = logging.getLogger(__name__)

try:
    import PyPDF2
    PDF_AVAILABLE = True
except ImportError:
    PyPDF2 = None  # type: ignore
    PDF_AVAILABLE = False

SECTION_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(abstract|introduction|related work|background|method(?:ology|s)?|"
    r"approach|experiments?|evaluation|results?|discussion|limitations?|future work|conclusion[s]?|references)\b",
    re.IGNORECASE,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_arxiv_id(raw_id: str) -> str:
    clean = (raw_id or "").strip()
    clean = re.sub(r"^arxiv:", "", clean, flags=re.IGNORECASE).strip()
    if "arxiv.org/" in clean:
        match = re.search(r"/(?:abs|pdf)/([^/?#]+)", clean)
        if match:
            clean = match.group(1)
    clean = re.sub(r"\.pdf$", "", clean, flags=re.IGNORECASE).strip()
    return clean


def _detect_section(text: str, default_section: str = "Body") -> str:
    for line in text.splitlines()[:6]:
        candidate = line.strip()
        if len(candidate) <= 80 and SECTION_HEADING_RE.match(candidate):
            return candidate
    return default_section


def chunk_pages(pages: list[tuple[int, str]], chunk_size: int = 1200, overlap: int = 150) -> list[dict[str, Any]]:
    """Split page-indexed text into traceable overlapping chunks."""
    chunks: list[dict[str, Any]] = []
    current_section = "Introduction"

    for page_num, page_text in pages:
        cleaned = re.sub(r"\s+\n", "\n", (page_text or "").strip())
        if not cleaned:
            continue
        detected = _detect_section(cleaned, default_section=current_section)
        current_section = detected

        start = 0
        while start < len(cleaned):
            end = min(len(cleaned), start + chunk_size)
            snippet = cleaned[start:end].strip()
            if snippet:
                chunks.append(
                    {
                        "chunk_id": str(uuid.uuid4())[:12],
                        "page_number": page_num,
                        "section": detected,
                        "text": snippet,
                    }
                )
            if end >= len(cleaned):
                break
            start = max(start + 1, end - overlap)
            if len(chunks) >= 120:
                return chunks
    return chunks


def _extract_pdf_pages_sync(file_bytes: bytes) -> list[tuple[int, str]]:
    if not PDF_AVAILABLE:
        raise RuntimeError("PyPDF2 is not installed.")
    reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
    pages: list[tuple[int, str]] = []
    for idx, page in enumerate(reader.pages[:60], start=1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append((idx, text))
    return pages


async def extract_pdf_pages(file_bytes: bytes) -> list[tuple[int, str]]:
    try:
        return await asyncio.to_thread(_extract_pdf_pages_sync, file_bytes)
    except Exception as exc:
        logger.error("PDF extraction failed", extra={"extra_fields": {"error": str(exc)}})
        raise ValueError(f"Failed to parse PDF file: {exc}") from exc


async def extract_arxiv_paper(arxiv_id: str, fetch_pdf: bool = True) -> Tuple[list[tuple[int, str]], dict[str, Any]]:
    clean_id = normalize_arxiv_id(arxiv_id)
    if not clean_id:
        raise ValueError("Invalid arXiv ID.")

    api_url = f"https://export.arxiv.org/api/query?id_list={clean_id}"
    async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
        response = await client.get(api_url)
        if response.status_code != 200:
            raise ValueError(f"arXiv API returned HTTP {response.status_code} for {clean_id}")

        root = ET.fromstring(response.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entry = root.find("atom:entry", ns)
        if entry is None:
            raise ValueError(f"arXiv paper not found: {clean_id}")

        title_el = entry.find("atom:title", ns)
        summary_el = entry.find("atom:summary", ns)
        published_el = entry.find("atom:published", ns)

        title = re.sub(r"\s+", " ", (title_el.text or "")).strip() if title_el is not None else f"arXiv:{clean_id}"
        if not title or title.lower() == "error":
            raise ValueError(f"arXiv paper not found: {clean_id}")

        abstract = re.sub(r"\s+", " ", (summary_el.text or "")).strip() if summary_el is not None else ""
        authors = ", ".join(
            (a.find("atom:name", ns).text or "").strip()
            for a in entry.findall("atom:author", ns)
            if a.find("atom:name", ns) is not None and (a.find("atom:name", ns).text or "").strip()
        )
        published = (published_el.text or "").strip() if published_el is not None else ""
        year = published[:4] if len(published) >= 4 and published[:4].isdigit() else str(datetime.now(timezone.utc).year)

        metadata = {
            "title": title,
            "authors": authors or None,
            "year": year,
            "abstract": abstract,
            "arxiv_id": clean_id,
            "source_url": f"https://arxiv.org/abs/{clean_id}",
        }

        pages: list[tuple[int, str]] = []
        if fetch_pdf and PDF_AVAILABLE:
            try:
                pdf_resp = await client.get(f"https://arxiv.org/pdf/{clean_id}.pdf", timeout=30.0)
                if pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF"):
                    pages = await extract_pdf_pages(pdf_resp.content)
            except Exception as exc:
                logger.warning(
                    "arXiv PDF fetch failed; using abstract fallback",
                    extra={"extra_fields": {"arxiv_id": clean_id, "error": str(exc)}},
                )

        if not pages:
            fallback_text = f"Title: {title}\nAuthors: {authors}\nYear: {year}\n\nAbstract:\n{abstract}"
            pages = [(1, fallback_text)]

        return pages, metadata


async def extract_url_pages(url: str) -> list[tuple[int, str]]:
    async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
        resp = await client.get(url)
        if resp.status_code >= 400:
            raise ValueError(f"URL returned HTTP {resp.status_code}")
        content_type = resp.headers.get("content-type", "").lower()
        if "pdf" in content_type or resp.content.startswith(b"%PDF"):
            return await extract_pdf_pages(resp.content)
        text = re.sub(r"<script.*?</script>", " ", resp.text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<style.*?</style>", " ", text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            raise ValueError("No readable text found at URL.")
        return [(1, text[:50000])]


async def extract_metadata_from_text(title_hint: str, content: str) -> dict[str, Any]:
    """Use LLM to extract validated structured research metadata with graceful fallback."""
    if not content.strip():
        return {"title": title_hint or "Untitled Paper"}

    prompt = (
        "Analyze this research paper excerpt and extract structured academic metadata.\n"
        "Return ONLY valid JSON with these keys (use null if unavailable):\n"
        "- title: string\n"
        "- authors: string\n"
        "- year: string (4-digit year)\n"
        "- abstract: string (max 500 chars)\n"
        "- methodology: string (models/algorithms/methods used, max 250 chars)\n"
        "- dataset: string (datasets/benchmarks used, max 250 chars)\n"
        "- key_findings: string (primary results/metrics, max 350 chars)\n"
        "- limitations: string (stated limitations, max 250 chars)\n"
        "- research_gaps: string (open gaps/future directions, max 250 chars)\n"
        "- tags: array of 2-5 short lowercase topic tags\n\n"
        f"Title hint: {title_hint}\n"
        f"Content excerpt:\n{content[:4000]}"
    )

    try:
        result = await llm_client.complete(
            system_prompt="You are a precise academic metadata extractor. Output strict JSON only.",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=900,
            temperature=0.1,
        )
        raw = llm_client.parse_json(result.text)
        if not raw.get("title"):
            raw["title"] = title_hint or "Untitled Paper"
        validated = PaperMetadata.model_validate(raw)
        return validated.model_dump(exclude_none=True)
    except LLMError as exc:
        logger.warning(
            "LLM metadata extraction skipped/failed; using heuristic metadata",
            extra={"extra_fields": {"error": str(exc)}},
        )
        return {"title": title_hint or "Untitled Paper"}
    except Exception as exc:
        logger.warning(
            "Metadata validation failed; using title hint",
            extra={"extra_fields": {"error": str(exc)}},
        )
        return {"title": title_hint or "Untitled Paper"}


async def enqueue_paper_ingestion(
    background_tasks: Optional[BackgroundTasks],
    source: PaperSource,
    content: Optional[str] = None,
    arxiv_id: Optional[str] = None,
    url: Optional[str] = None,
    file_bytes: Optional[bytes] = None,
    filename: Optional[str] = None,
    user_metadata: Optional[dict[str, Any]] = None,
    paper_repo: Optional[PaperRepository] = None,
    job_repo: Optional[JobRepository] = None,
) -> dict[str, Any]:
    """Create initial Paper + IngestionJob records in MongoDB and schedule background execution."""
    p_repo = paper_repo or PaperRepository()
    j_repo = job_repo or JobRepository()

    clean_arxiv = normalize_arxiv_id(arxiv_id) if arxiv_id else None
    if clean_arxiv:
        existing = await p_repo.get_by_arxiv_id(clean_arxiv)
        if existing:
            return existing

    paper_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())
    now = _now_iso()
    meta = dict(user_metadata or {})

    initial_title = (
        meta.get("title")
        or (f"arXiv:{clean_arxiv}" if clean_arxiv else None)
        or filename
        or url
        or (content[:80].strip() + "..." if content else "New Paper")
    )

    paper_doc: dict[str, Any] = {
        "id": paper_id,
        "title": initial_title,
        "authors": meta.get("authors"),
        "year": meta.get("year"),
        "abstract": meta.get("abstract"),
        "methodology": meta.get("methodology"),
        "dataset": meta.get("dataset"),
        "key_findings": meta.get("key_findings"),
        "limitations": meta.get("limitations"),
        "research_gaps": meta.get("research_gaps"),
        "source": source.value if isinstance(source, PaperSource) else source,
        "source_url": meta.get("source_url") or url,
        "arxiv_id": clean_arxiv,
        "status": PaperStatus.PENDING.value,
        "cognee_status": "pending",
        "rating": None,
        "feedback": None,
        "tags": meta.get("tags", []),
        "chunks": [],
        "content_preview": None,
        "page_count": 0,
        "job_id": job_id,
        "error": None,
        "created_at": now,
        "updated_at": now,
    }

    job_doc: dict[str, Any] = {
        "id": job_id,
        "paper_id": paper_id,
        "source": paper_doc["source"],
        "status": JobStatus.PENDING.value,
        "progress": 0,
        "stage": "queued",
        "error": None,
        "created_at": now,
        "updated_at": now,
        "completed_at": None,
    }

    await p_repo.create(paper_doc)
    await j_repo.create(job_doc)

    if background_tasks is not None:
        background_tasks.add_task(
            run_ingestion_job,
            paper_id=paper_id,
            job_id=job_id,
            source=source,
            content=content,
            arxiv_id=clean_arxiv,
            url=url,
            file_bytes=file_bytes,
            filename=filename,
            user_metadata=meta,
            paper_repo=p_repo,
            job_repo=j_repo,
        )
    else:
        await run_ingestion_job(
            paper_id=paper_id,
            job_id=job_id,
            source=source,
            content=content,
            arxiv_id=clean_arxiv,
            url=url,
            file_bytes=file_bytes,
            filename=filename,
            user_metadata=meta,
            paper_repo=p_repo,
            job_repo=j_repo,
        )
        paper_doc = await p_repo.get_by_id(paper_id, include_chunks=False) or paper_doc

    return paper_doc


async def run_ingestion_job(
    paper_id: str,
    job_id: str,
    source: PaperSource,
    content: Optional[str] = None,
    arxiv_id: Optional[str] = None,
    url: Optional[str] = None,
    file_bytes: Optional[bytes] = None,
    filename: Optional[str] = None,
    user_metadata: Optional[dict[str, Any]] = None,
    paper_repo: Optional[PaperRepository] = None,
    job_repo: Optional[JobRepository] = None,
) -> dict[str, Any]:
    """Execute full paper extraction, chunking, metadata enrichment, and Cognee indexing."""
    p_repo = paper_repo or PaperRepository()
    j_repo = job_repo or JobRepository()
    metadata: dict[str, Any] = dict(user_metadata or {})

    try:
        await p_repo.update(paper_id, {"status": PaperStatus.PROCESSING.value})
        await j_repo.update_status(job_id, JobStatus.PROCESSING.value, 15, "fetching_source")

        pages: list[tuple[int, str]] = []
        if source == PaperSource.ARXIV and arxiv_id:
            pages, arxiv_meta = await extract_arxiv_paper(arxiv_id)
            metadata = {**arxiv_meta, **{k: v for k, v in metadata.items() if v}}
        elif source == PaperSource.PDF and file_bytes:
            pages = await extract_pdf_pages(file_bytes)
            if not metadata.get("title"):
                metadata["title"] = filename or "Uploaded Paper"
        elif source == PaperSource.URL and url:
            pages = await extract_url_pages(url)
            if not metadata.get("title"):
                metadata["title"] = url
        elif source == PaperSource.TEXT and content:
            pages = [(1, content)]
            if not metadata.get("title"):
                metadata["title"] = content[:80].strip() + ("..." if len(content) > 80 else "")
        else:
            raise ValueError(f"Unsupported or incomplete ingestion payload for source={source}")

        if not pages:
            raise ValueError("No readable text could be extracted from this paper.")

        await j_repo.update_status(job_id, JobStatus.PROCESSING.value, 45, "chunking_content")
        chunks = chunk_pages(pages)
        full_text = "\n\n".join(text for _, text in pages)

        await j_repo.update_status(job_id, JobStatus.PROCESSING.value, 65, "extracting_metadata")
        if not metadata.get("methodology") or not metadata.get("key_findings"):
            enriched = await extract_metadata_from_text(metadata.get("title", ""), full_text)
            for key, val in enriched.items():
                if val and not metadata.get(key):
                    metadata[key] = val

        await j_repo.update_status(job_id, JobStatus.PROCESSING.value, 85, "indexing_knowledge_graph")
        cognee_ok = await remember_paper(
            paper_id=paper_id,
            content=full_text,
            metadata=metadata,
        )

        updated_paper = await p_repo.update(
            paper_id,
            {
                "title": metadata.get("title", "Untitled Paper"),
                "authors": metadata.get("authors"),
                "year": metadata.get("year"),
                "abstract": metadata.get("abstract"),
                "methodology": metadata.get("methodology"),
                "dataset": metadata.get("dataset"),
                "key_findings": metadata.get("key_findings"),
                "limitations": metadata.get("limitations"),
                "research_gaps": metadata.get("research_gaps"),
                "source_url": metadata.get("source_url") or url,
                "arxiv_id": metadata.get("arxiv_id") or arxiv_id,
                "tags": metadata.get("tags") or [],
                "chunks": chunks,
                "content_preview": full_text[:1500],
                "page_count": len(pages),
                "cognee_status": "indexed" if cognee_ok else "fallback_only",
                "status": PaperStatus.READY.value,
                "error": None,
            },
        )
        await j_repo.update_status(job_id, JobStatus.COMPLETED.value, 100, "completed")
        await query_cache.invalidate_all()
        logger.info(
            "Paper ingestion completed",
            extra={"extra_fields": {"paper_id": paper_id, "job_id": job_id, "chunks": len(chunks)}},
        )
        return updated_paper or {}

    except Exception as exc:
        err_msg = str(exc)
        logger.error(
            "Paper ingestion failed",
            extra={"extra_fields": {"paper_id": paper_id, "job_id": job_id, "error": err_msg}},
        )
        await p_repo.update(
            paper_id,
            {
                "status": PaperStatus.FAILED.value,
                "cognee_status": "failed",
                "error": err_msg,
            },
        )
        await j_repo.update_status(job_id, JobStatus.FAILED.value, 100, "failed", error=err_msg)
        return {"id": paper_id, "status": PaperStatus.FAILED.value, "error": err_msg}


async def delete_paper_and_memory(
    paper_id: str,
    paper_repo: Optional[PaperRepository] = None,
) -> bool:
    p_repo = paper_repo or PaperRepository()
    await forget_paper(paper_id)
    deleted = await p_repo.delete(paper_id)
    if deleted:
        await query_cache.invalidate_all()
    return deleted
