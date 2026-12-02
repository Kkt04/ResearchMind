import json
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.llm_client import LLMResult
from app.main import app


async def _seed_two_papers(fake_db):
    for idx in (1, 2):
        await fake_db["papers"].insert_one(
            {
                "id": f"rev-paper-{idx}",
                "title": f"Research Paper {idx}",
                "authors": f"Author {idx}",
                "year": f"202{idx}",
                "abstract": f"Abstract for paper {idx}.",
                "methodology": f"Method {idx}",
                "dataset": f"Dataset {idx}",
                "key_findings": f"Findings {idx}",
                "limitations": f"Limitations {idx}",
                "research_gaps": f"Gaps {idx}",
                "source": "text",
                "status": "ready",
                "rating": 5 if idx == 1 else 3,
                "tags": ["ml"],
                "chunks": [{"chunk_id": f"c{idx}", "page_number": 1, "section": "Abstract", "text": f"Text {idx}"}],
                "created_at": f"2026-01-0{idx}T00:00:00+00:00",
            }
        )


@pytest.mark.asyncio
async def test_feedback_updates_rating_and_invalidates_cache(fake_db, monkeypatch):
    await _seed_two_papers(fake_db)
    improved = []

    async def mock_improve(paper_id: str, feedback: str, rating: int):
        improved.append((paper_id, rating, feedback))
        return True

    monkeypatch.setattr("app.api.feedback.improve_paper", mock_improve)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/api/feedback/",
            json={"paper_id": "rev-paper-2", "rating": 5, "feedback": "Very strong benchmark methodology"},
        )
        assert resp.status_code == 200
        assert resp.json()["success"] is True
        assert improved == [("rev-paper-2", 5, "Very strong benchmark methodology")]

        updated = await client.get("/api/papers/rev-paper-2")
        assert updated.json()["rating"] == 5

        missing = await client.post(
            "/api/feedback/",
            json={"paper_id": "nonexistent", "rating": 4, "feedback": "Missing"},
        )
        assert missing.status_code == 404


@pytest.mark.asyncio
async def test_generate_review_persists_and_lists(fake_db, monkeypatch):
    await _seed_two_papers(fake_db)

    async def mock_complete(*args, **kwargs):
        return LLMResult(
            text="## 1. Introduction & Scope\nSynthesizing [1] and [2].\n\n## 2. Conclusion\nFuture work needed.",
            provider="anthropic",
            model="claude-mock",
        )

    monkeypatch.setattr("app.services.review_service.llm_client.complete", mock_complete)
    monkeypatch.setattr("app.services.review_service.recall_for_review", lambda *a, **k: _async_empty())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/api/generate/review",
            json={"title": "ML Survey", "focus_area": "benchmarks"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["id"]
        assert body["total_papers"] == 2
        assert len(body["sections"]) == 2
        assert len(body["citations"]) == 2

        listed = await client.get("/api/generate/reviews")
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        deleted = await client.delete(f"/api/generate/reviews/{body['id']}")
        assert deleted.status_code == 200


@pytest.mark.asyncio
async def test_stream_literature_review_sse(fake_db, monkeypatch):
    await _seed_two_papers(fake_db)

    async def mock_stream(*args, **kwargs):
        for chunk in ["## 1. Introduction\n", "Grounded overview [1]."]:
            yield chunk

    monkeypatch.setattr("app.services.review_service.llm_client.stream", mock_stream)
    monkeypatch.setattr("app.services.review_service.recall_for_review", lambda *a, **k: _async_empty())

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/api/generate/review/stream",
            json={"title": "Streamed Review", "focus_area": ""},
        )
        assert resp.status_code == 200
        assert "event: meta" in resp.text
        assert "event: token" in resp.text
        assert "event: done" in resp.text
        done_block = [b for b in resp.text.split("\n\n") if "event: done" in b][0]
        data_line = [l for l in done_block.splitlines() if l.startswith("data:")][0]
        done_payload = json.loads(data_line[5:].strip())
        assert done_payload["total_papers"] == 2
        assert done_payload["sections"][0]["heading"] == "1. Introduction"


async def _async_empty():
    return []
