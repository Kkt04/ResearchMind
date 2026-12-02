from fastapi import APIRouter, HTTPException

from app.core.cache import query_cache
from app.core.cognee_client import improve_paper
from app.db.repositories import PaperRepository
from app.models.schemas import FeedbackRequest, FeedbackResponse

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("/", response_model=FeedbackResponse)
async def submit_feedback(request: FeedbackRequest):
    repo = PaperRepository()
    paper = await repo.get_by_id(request.paper_id, include_chunks=False)
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")

    await improve_paper(request.paper_id, request.feedback, request.rating)
    await repo.update(
        request.paper_id,
        {"rating": request.rating, "feedback": request.feedback},
    )
    await query_cache.invalidate_all()

    weight_change = (
        "increased" if request.rating >= 4 else "decreased" if request.rating <= 2 else "unchanged"
    )
    return {
        "success": True,
        "message": f"Feedback recorded. Paper credibility weight {weight_change}.",
    }
