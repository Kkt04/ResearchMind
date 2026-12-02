from datetime import datetime
from enum import Enum
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class PaperStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class PaperSource(str, Enum):
    PDF = "pdf"
    ARXIV = "arxiv"
    URL = "url"
    TEXT = "text"


class PaperChunk(BaseModel):
    chunk_id: str
    page_number: int = 1
    section: Optional[str] = None
    text: str


class Citation(BaseModel):
    paper_id: str
    title: str
    authors: Optional[str] = None
    year: Optional[str] = None
    page_number: Optional[int] = None
    section: Optional[str] = None
    excerpt: str = ""
    source_url: Optional[str] = None
    relevance_score: float = 0.0


class PaperMetadata(BaseModel):
    title: str
    authors: Optional[str] = None
    year: Optional[str] = None
    abstract: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    source_url: Optional[str] = None
    methodology: Optional[str] = None
    dataset: Optional[str] = None
    key_findings: Optional[str] = None
    limitations: Optional[str] = None
    research_gaps: Optional[str] = None
    tags: Optional[List[str]] = Field(default_factory=list)


class PaperCreate(BaseModel):
    source: PaperSource
    content: Optional[str] = None
    arxiv_id: Optional[str] = None
    url: Optional[str] = None
    metadata: Optional[PaperMetadata] = None


class ArxivIngestRequest(BaseModel):
    arxiv_id: str = Field(..., min_length=3, max_length=200)


class TextIngestRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=500)
    content: str = Field(..., min_length=20, max_length=200000)


class UrlIngestRequest(BaseModel):
    url: HttpUrl
    title: Optional[str] = Field(default=None, max_length=500)


class PaperResponse(BaseModel):
    id: str
    title: str
    authors: Optional[str] = None
    year: Optional[str] = None
    abstract: Optional[str] = None
    methodology: Optional[str] = None
    dataset: Optional[str] = None
    key_findings: Optional[str] = None
    limitations: Optional[str] = None
    research_gaps: Optional[str] = None
    arxiv_id: Optional[str] = None
    source_url: Optional[str] = None
    source: PaperSource
    status: PaperStatus
    cognee_status: Optional[str] = "pending"
    rating: Optional[int] = None
    feedback: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    page_count: int = 0
    job_id: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PaperDetailResponse(PaperResponse):
    chunks: List[PaperChunk] = Field(default_factory=list)
    content_preview: Optional[str] = None


class PaperListResponse(BaseModel):
    papers: List[PaperResponse]
    total: int
    page: int = 1
    limit: int = 20
    has_next: bool = False


class TagCount(BaseModel):
    tag: str
    count: int


class PaperStatsResponse(BaseModel):
    total_papers: int = 0
    by_status: Dict[str, int] = Field(default_factory=dict)
    by_source: Dict[str, int] = Field(default_factory=dict)
    average_rating: Optional[float] = None
    rated_count: int = 0
    top_tags: List[TagCount] = Field(default_factory=list)


class IngestionJobResponse(BaseModel):
    id: str
    paper_id: str
    source: PaperSource
    status: JobStatus
    progress: int = Field(default=0, ge=0, le=100)
    stage: str = "queued"
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime] = None


class JobListResponse(BaseModel):
    jobs: List[IngestionJobResponse]
    total: int


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=1500)
    paper_ids: Optional[List[str]] = None
    mode: Optional[Literal["full", "gaps", "methods", "datasets", "findings"]] = "full"


class QueryResponse(BaseModel):
    query: str
    answer: str
    sources: List[str] = Field(default_factory=list)
    citations: List[Citation] = Field(default_factory=list)
    insufficient_evidence: bool = False
    cached: bool = False
    mode: str = "full"


class FeedbackRequest(BaseModel):
    paper_id: str
    rating: int = Field(..., ge=1, le=5)
    feedback: str = Field(..., min_length=1, max_length=2000)


class FeedbackResponse(BaseModel):
    success: bool
    message: str


class ReviewRequest(BaseModel):
    title: Optional[str] = Field(default="Literature Review", max_length=300)
    focus_area: Optional[str] = Field(default="", max_length=500)
    paper_ids: Optional[List[str]] = None


class ReviewSection(BaseModel):
    heading: str
    content: str


class ReviewResponse(BaseModel):
    id: Optional[str] = None
    title: str
    focus_area: str = ""
    sections: List[ReviewSection]
    citations: List[Citation] = Field(default_factory=list)
    total_papers: int
    model_used: Optional[str] = None
    generated_at: datetime


class ReviewListResponse(BaseModel):
    reviews: List[ReviewResponse]
    total: int
    page: int = 1
    limit: int = 20
    has_next: bool = False


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=12000)
    citations: List[Citation] = Field(default_factory=list)
    insufficient_evidence: bool = False
    created_at: Optional[datetime] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: List[ChatMessage] = Field(default_factory=list)
    conversation_id: Optional[str] = None
    paper_ids: Optional[List[str]] = None
    mode: Literal["full", "gaps", "methods", "datasets", "findings"] = "full"


class ChatResponse(BaseModel):
    conversation_id: Optional[str] = None
    response: str
    sources_used: List[str] = Field(default_factory=list)
    citations: List[Citation] = Field(default_factory=list)
    insufficient_evidence: bool = False


class ConversationSummary(BaseModel):
    id: str
    title: str
    mode: str = "full"
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationDetail(BaseModel):
    id: str
    title: str
    mode: str = "full"
    paper_ids: Optional[List[str]] = None
    messages: List[ChatMessage] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    conversations: List[ConversationSummary]
    total: int
    page: int = 1
    limit: int = 20
    has_next: bool = False
