import pytest
from httpx import ASGITransport, AsyncClient

from app.core.llm_client import LLMResult
from app.main import app


@pytest.mark.asyncio
async def test_ingest_text_paper_background_and_job_status(fake_db, monkeypatch):
    async def mock_complete(*args, **kwargs):
        return LLMResult(
            text='{"title": "Sparse Attention Study", "authors": "A. Researcher", "year": "2024", '
                 '"abstract": "Studies sparse attention.", "methodology": "Block-sparse attention", '
                 '"dataset": "LongBench", "key_findings": "2x speedup with 91% accuracy", '
                 '"limitations": "GPU kernel tuning needed", "research_gaps": "Dynamic sparsity", '
                 '"tags": ["attention", "efficiency"]}',
            provider="anthropic",
            model="claude-mock",
        )

    async def mock_remember(*args, **kwargs):
        return True

    monkeypatch.setattr("app.services.paper_service.llm_client.complete", mock_complete)
    monkeypatch.setattr("app.services.paper_service.remember_paper", mock_remember)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/api/papers/text",
            json={
                "title": "Sparse Attention Study",
                "content": "We investigate block-sparse attention mechanisms for long sequences on LongBench.",
            },
        )
        assert resp.status_code == 202
        created = resp.json()
        assert created["job_id"]
        paper_id = created["id"]
        job_id = created["job_id"]

        # Verify paper & job transitioned cleanly to ready/completed
        paper_resp = await client.get(f"/api/papers/{paper_id}")
        assert paper_resp.status_code == 200
        detail = paper_resp.json()
        assert detail["status"] == "ready"
        assert detail["cognee_status"] == "indexed"
        assert detail["methodology"] == "Block-sparse attention"
        assert len(detail["chunks"]) >= 1

        job_resp = await client.get(f"/api/papers/jobs/{job_id}")
        assert job_resp.status_code == 200
        job_data = job_resp.json()
        assert job_data["status"] == "completed"
        assert job_data["progress"] == 100


@pytest.mark.asyncio
async def test_ingest_arxiv_paper_and_deduplication(fake_db, monkeypatch):
    async def mock_extract_arxiv(arxiv_id: str, fetch_pdf: bool = True):
        return (
            [(1, "Page 1 text about GraphRAG and Leiden clustering."), (2, "Page 2 results 83% win rate.")],
            {
                "title": "GraphRAG Paper",
                "authors": "D. Edge",
                "year": "2024",
                "abstract": "Entity graph RAG.",
                "arxiv_id": "2404.16130",
                "source_url": "https://arxiv.org/abs/2404.16130",
            },
        )

    async def mock_complete(*args, **kwargs):
        return LLMResult(
            text='{"title": "GraphRAG Paper", "methodology": "Entity Graph + Leiden", "dataset": "Podcasts", '
                 '"key_findings": "83% win rate", "tags": ["graphrag"]}',
            provider="anthropic",
            model="claude-mock",
        )

    monkeypatch.setattr("app.services.paper_service.extract_arxiv_paper", mock_extract_arxiv)
    monkeypatch.setattr("app.services.paper_service.llm_client.complete", mock_complete)
    monkeypatch.setattr("app.services.paper_service.remember_paper", lambda **kwargs: _async_bool(True))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1 = await client.post("/api/papers/arxiv?sync=true", json={"arxiv_id": "https://arxiv.org/abs/2404.16130"})
        assert r1.status_code == 202
        p1 = r1.json()
        assert p1["arxiv_id"] == "2404.16130"
        assert p1["page_count"] == 2

        # Re-submitting same arXiv ID returns existing paper without duplicating
        r2 = await client.post("/api/papers/arxiv?sync=true", json={"arxiv_id": "2404.16130"})
        assert r2.status_code == 202
        assert r2.json()["id"] == p1["id"]


@pytest.mark.asyncio
async def test_upload_pdf_validation_and_success(fake_db, monkeypatch):
    async def mock_pdf_pages(file_bytes: bytes):
        return [(1, "Page 1: Transformer architecture."), (2, "Page 2: WMT 2014 BLEU 28.4.")]

    async def mock_complete(*args, **kwargs):
        return LLMResult(
            text='{"title": "Attention Is All You Need", "methodology": "Self-Attention", "tags": ["nlp"]}',
            provider="anthropic",
            model="claude-mock",
        )

    monkeypatch.setattr("app.services.paper_service.extract_pdf_pages", mock_pdf_pages)
    monkeypatch.setattr("app.services.paper_service.llm_client.complete", mock_complete)
    monkeypatch.setattr("app.services.paper_service.remember_paper", lambda **kwargs: _async_bool(False))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Reject wrong file extension
        bad_ext = await client.post(
            "/api/papers/upload-pdf",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert bad_ext.status_code == 400

        # Reject invalid PDF magic header
        bad_sig = await client.post(
            "/api/papers/upload-pdf",
            files={"file": ("fake.pdf", b"not-a-pdf", "application/pdf")},
        )
        assert bad_sig.status_code == 400

        # Valid PDF upload
        ok = await client.post(
            "/api/papers/upload-pdf?sync=true",
            files={"file": ("attention.pdf", b"%PDF-1.4 mock binary content", "application/pdf")},
            data={"title": "Attention Is All You Need", "year": "2017"},
        )
        assert ok.status_code == 202
        body = ok.json()
        assert body["status"] == "ready"
        assert body["cognee_status"] == "fallback_only"
        assert body["page_count"] == 2


@pytest.mark.asyncio
async def test_list_papers_pagination_filtering_and_stats(fake_db, monkeypatch):
    monkeypatch.setattr("app.services.paper_service.remember_paper", lambda **kwargs: _async_bool(False))

    async def mock_complete(*args, **kwargs):
        return LLMResult(text='{"methodology": "CNN", "tags": ["vision"]}', provider="anthropic", model="mock")

    monkeypatch.setattr("app.services.paper_service.llm_client.complete", mock_complete)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created_ids = []
        for idx in range(5):
            r = await client.post(
                "/api/papers/text?sync=true",
                json={"title": f"Vision Study {idx}", "content": f"Detailed computer vision experiments {idx}."},
            )
            assert r.status_code == 202
            created_ids.append(r.json()["id"])

        await client.post("/api/feedback/", json={"paper_id": created_ids[0], "rating": 5, "feedback": "Strong"})
        await client.post("/api/feedback/", json={"paper_id": created_ids[1], "rating": 3, "feedback": "Good"})

        page1 = await client.get("/api/papers/?page=1&limit=2")
        assert page1.status_code == 200
        d1 = page1.json()
        assert d1["total"] == 5
        assert len(d1["papers"]) == 2
        assert d1["has_next"] is True

        search_res = await client.get("/api/papers/?search=Study%203")
        assert search_res.status_code == 200
        assert search_res.json()["total"] == 1

        stats = await client.get("/api/papers/stats")
        assert stats.status_code == 200
        s = stats.json()
        assert s["total_papers"] == 5
        assert s["rated_count"] == 2
        assert s["average_rating"] == 4.0
        assert s["by_source"]["text"] == 5


@pytest.mark.asyncio
async def test_delete_paper_removes_from_db_and_calls_forget(fake_db, monkeypatch):
    forgotten = []

    async def mock_forget(paper_id: str):
        forgotten.append(paper_id)
        return True

    async def mock_complete(*args, **kwargs):
        return LLMResult(text='{"title": "To Delete"}', provider="anthropic", model="mock")

    monkeypatch.setattr("app.services.paper_service.forget_paper", mock_forget)
    monkeypatch.setattr("app.services.paper_service.llm_client.complete", mock_complete)
    monkeypatch.setattr("app.services.paper_service.remember_paper", lambda **kwargs: _async_bool(False))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post(
            "/api/papers/text?sync=true",
            json={"title": "To Delete", "content": "Temporary paper content for deletion test."},
        )
        pid = r.json()["id"]

        del_r = await client.delete(f"/api/papers/{pid}")
        assert del_r.status_code == 200
        assert pid in forgotten

        get_r = await client.get(f"/api/papers/{pid}")
        assert get_r.status_code == 404


async def _async_bool(val: bool) -> bool:
    return val
