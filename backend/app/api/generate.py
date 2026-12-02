from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.core.rate_limiter import enforce_rate_limit
from app.db.repositories import ReviewRepository
from app.models.schemas import ReviewListResponse, ReviewRequest, ReviewResponse
from app.services.review_service import (
    generate_literature_review,
    stream_literature_review_events,
)

router = APIRouter(prefix="/generate", tags=["generate"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@router.post("/review", response_model=ReviewResponse, dependencies=[Depends(enforce_rate_limit)])
async def generate_review(request: ReviewRequest):
    return await generate_literature_review(
        title=request.title or "Literature Review",
        focus_area=request.focus_area or "",
        paper_ids=request.paper_ids,
    )


@router.post("/review/stream", dependencies=[Depends(enforce_rate_limit)])
async def generate_review_stream(request: ReviewRequest):
    return StreamingResponse(
        stream_literature_review_events(
            title=request.title or "Literature Review",
            focus_area=request.focus_area or "",
            paper_ids=request.paper_ids,
        ),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get("/reviews", response_model=ReviewListResponse)
async def list_reviews(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
):
    repo = ReviewRepository()
    reviews, total = await repo.list_reviews(page=page, limit=limit)
    return {
        "reviews": reviews,
        "total": total,
        "page": page,
        "limit": limit,
        "has_next": (page * limit) < total,
    }


@router.get("/reviews/{review_id}", response_model=ReviewResponse)
async def get_review(review_id: str):
    repo = ReviewRepository()
    review = await repo.get_by_id(review_id)
    if not review:
        raise HTTPException(status_code=404, detail="Literature review not found")
    return review


@router.delete("/reviews/{review_id}")
async def delete_review(review_id: str):
    repo = ReviewRepository()
    deleted = await repo.delete(review_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Literature review not found")
    return {"success": True, "message": "Literature review deleted"}
