from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.core.rate_limiter import enforce_rate_limit
from app.db.repositories import ConversationRepository
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationListResponse,
    QueryRequest,
    QueryResponse,
)
from app.services.query_service import (
    chat_with_memory,
    process_query,
    stream_chat_events,
    stream_query_events,
)

router = APIRouter(prefix="/query", tags=["query"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@router.post("/", response_model=QueryResponse, dependencies=[Depends(enforce_rate_limit)])
async def query_papers(request: QueryRequest):
    return await process_query(
        query=request.query,
        paper_ids=request.paper_ids,
        mode=request.mode or "full",
    )


@router.post("/stream", dependencies=[Depends(enforce_rate_limit)])
async def query_papers_stream(request: QueryRequest):
    return StreamingResponse(
        stream_query_events(
            query=request.query,
            paper_ids=request.paper_ids,
            mode=request.mode or "full",
        ),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(enforce_rate_limit)])
async def chat(request: ChatRequest):
    history = [{"role": m.role, "content": m.content} for m in request.history]
    return await chat_with_memory(
        message=request.message,
        history=history,
        conversation_id=request.conversation_id,
        paper_ids=request.paper_ids,
        mode=request.mode,
    )


@router.post("/chat/stream", dependencies=[Depends(enforce_rate_limit)])
async def chat_stream(request: ChatRequest):
    history = [{"role": m.role, "content": m.content} for m in request.history]
    return StreamingResponse(
        stream_chat_events(
            message=request.message,
            history=history,
            conversation_id=request.conversation_id,
            paper_ids=request.paper_ids,
            mode=request.mode,
        ),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    repo = ConversationRepository()
    conversations, total = await repo.list_conversations(page=page, limit=limit)
    return {
        "conversations": conversations,
        "total": total,
        "page": page,
        "limit": limit,
        "has_next": (page * limit) < total,
    }


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: str):
    repo = ConversationRepository()
    conv = await repo.get_by_id(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str):
    repo = ConversationRepository()
    deleted = await repo.delete(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"success": True, "message": "Conversation deleted"}
