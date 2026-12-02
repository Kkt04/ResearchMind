import logging
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.core.rate_limiter import enforce_rate_limit
from app.db.repositories import JobRepository, PaperRepository
from app.models.schemas import (
    ArxivIngestRequest,
    IngestionJobResponse,
    JobListResponse,
    PaperCreate,
    PaperDetailResponse,
    PaperListResponse,
    PaperResponse,
    PaperSource,
    PaperStatsResponse,
    TextIngestRequest,
    UrlIngestRequest,
)
from app.services import paper_service

router = APIRouter(prefix="/papers", tags=["papers"])
logger = logging.getLogger(__name__)

MAX_PDF_BYTES = 20 * 1024 * 1024


@router.get("/", response_model=PaperListResponse)
async def list_papers(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    source: Optional[str] = Query(None),
    search: Optional[str] = Query(None, max_length=200),
):
    repo = PaperRepository()
    papers, total = await repo.list_papers(
        page=page,
        limit=limit,
        status=status_filter,
        source=source,
        search=search,
    )
    return {
        "papers": papers,
        "total": total,
        "page": page,
        "limit": limit,
        "has_next": (page * limit) < total,
    }


@router.get("/stats", response_model=PaperStatsResponse)
async def get_library_stats():
    repo = PaperRepository()
    return await repo.get_stats()


@router.get("/jobs", response_model=JobListResponse)
async def list_ingestion_jobs(
    limit: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
):
    repo = JobRepository()
    jobs, total = await repo.list_recent(limit=limit, status=status_filter)
    return {"jobs": jobs, "total": total}


@router.get("/jobs/{job_id}", response_model=IngestionJobResponse)
async def get_ingestion_job(job_id: str):
    repo = JobRepository()
    job = await repo.get_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found")
    return job


@router.get("/{paper_id}", response_model=PaperDetailResponse)
async def get_paper(paper_id: str):
    repo = PaperRepository()
    paper = await repo.get_by_id(paper_id, include_chunks=True)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    return paper


@router.post(
    "/upload-pdf",
    response_model=PaperResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    authors: Optional[str] = Form(None),
    year: Optional[str] = Form(None),
    sync: bool = Query(False),
):
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty")
    if len(file_bytes) > MAX_PDF_BYTES:
        raise HTTPException(status_code=400, detail="File too large (max 20MB)")
    if not file_bytes.lstrip()[:5].startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Invalid PDF signature")

    metadata = {}
    if title:
        metadata["title"] = title.strip()
    if authors:
        metadata["authors"] = authors.strip()
    if year:
        metadata["year"] = year.strip()

    paper = await paper_service.enqueue_paper_ingestion(
        background_tasks=None if sync else background_tasks,
        source=PaperSource.PDF,
        file_bytes=file_bytes,
        filename=filename,
        user_metadata=metadata,
    )
    return paper


@router.post(
    "/arxiv",
    response_model=PaperResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def add_arxiv_paper(
    payload: ArxivIngestRequest,
    background_tasks: BackgroundTasks,
    sync: bool = Query(False),
):
    paper = await paper_service.enqueue_paper_ingestion(
        background_tasks=None if sync else background_tasks,
        source=PaperSource.ARXIV,
        arxiv_id=payload.arxiv_id.strip(),
    )
    return paper


@router.post(
    "/text",
    response_model=PaperResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def add_text_paper(
    payload: TextIngestRequest,
    background_tasks: BackgroundTasks,
    sync: bool = Query(False),
):
    metadata = {"title": payload.title.strip()} if payload.title and payload.title.strip() else None
    paper = await paper_service.enqueue_paper_ingestion(
        background_tasks=None if sync else background_tasks,
        source=PaperSource.TEXT,
        content=payload.content.strip(),
        user_metadata=metadata,
    )
    return paper


@router.post(
    "/url",
    response_model=PaperResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def add_url_paper(
    payload: UrlIngestRequest,
    background_tasks: BackgroundTasks,
    sync: bool = Query(False),
):
    metadata = {"title": payload.title.strip()} if payload.title and payload.title.strip() else None
    paper = await paper_service.enqueue_paper_ingestion(
        background_tasks=None if sync else background_tasks,
        source=PaperSource.URL,
        url=str(payload.url),
        user_metadata=metadata,
    )
    return paper


@router.post(
    "/",
    response_model=PaperResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def add_paper_unified(
    payload: PaperCreate,
    background_tasks: BackgroundTasks,
    sync: bool = Query(False),
):
    if payload.source == PaperSource.ARXIV and not payload.arxiv_id:
        raise HTTPException(status_code=400, detail="arxiv_id is required when source is 'arxiv'")
    if payload.source == PaperSource.TEXT and not payload.content:
        raise HTTPException(status_code=400, detail="content is required when source is 'text'")
    if payload.source == PaperSource.URL and not payload.url:
        raise HTTPException(status_code=400, detail="url is required when source is 'url'")
    if payload.source == PaperSource.PDF:
        raise HTTPException(status_code=400, detail="Use /api/papers/upload-pdf for PDF uploads")

    meta = payload.metadata.model_dump(exclude_none=True) if payload.metadata else None
    return await paper_service.enqueue_paper_ingestion(
        background_tasks=None if sync else background_tasks,
        source=payload.source,
        content=payload.content,
        arxiv_id=payload.arxiv_id,
        url=payload.url,
        user_metadata=meta,
    )


@router.delete("/{paper_id}")
async def delete_paper(paper_id: str):
    repo = PaperRepository()
    paper = await repo.get_by_id(paper_id, include_chunks=False)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")

    await paper_service.delete_paper_and_memory(paper_id, paper_repo=repo)
    return {"success": True, "message": f"Paper '{paper.get('title')}' removed from library and knowledge graph"}
