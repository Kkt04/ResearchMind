import httpx
import pytest
from anthropic import APITimeoutError
from httpx import ASGITransport, AsyncClient

from app.core.llm_client import LLMClient, LLMError, LLMUnavailableError
from app.core.rate_limiter import SlidingWindowRateLimiter
from app.main import app
from app.services.paper_service import extract_metadata_from_text


@pytest.mark.asyncio
async def test_llm_client_retries_on_timeout_and_sanitizes_secret(monkeypatch):
    client = LLMClient()
    attempts = 0

    class FakeMessages:
        async def create(self, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts < 2:
                raise APITimeoutError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
            raise RuntimeError("Unexpected failure with key sk-ant-secret1234567890")

    class FakeAnthropic:
        messages = FakeMessages()

    monkeypatch.setattr("app.core.llm_client.settings.anthropic_api_key", "sk-ant-secret1234567890")
    monkeypatch.setattr("app.core.llm_client.settings.llm_provider", "anthropic")
    monkeypatch.setattr("app.core.llm_client.settings.llm_max_retries", 2)
    monkeypatch.setattr(client, "_get_anthropic", lambda: FakeAnthropic())

    with pytest.raises(LLMError) as exc_info:
        await client.complete("system", [{"role": "user", "content": "hi"}])

    assert attempts == 2
    assert "sk-ant-secret1234567890" not in str(exc_info.value)
    assert "[REDACTED]" in str(exc_info.value)


@pytest.mark.asyncio
async def test_malformed_llm_json_metadata_falls_back_cleanly(monkeypatch):
    async def mock_complete(*args, **kwargs):
        from app.core.llm_client import LLMResult
        return LLMResult(text="Sorry, I cannot output JSON right now.", provider="anthropic", model="mock")

    monkeypatch.setattr("app.services.paper_service.llm_client.complete", mock_complete)
    result = await extract_metadata_from_text("Fallback Paper Title", "Some paper content")
    assert result == {"title": "Fallback Paper Title"}


@pytest.mark.asyncio
async def test_query_graceful_fallback_when_llm_unavailable(fake_db, monkeypatch):
    await fake_db["papers"].insert_one(
        {
            "id": "p-fallback",
            "title": "Transformer Efficiency Survey",
            "authors": "J. Doe",
            "year": "2024",
            "abstract": "Examines flash attention and sparse kernels.",
            "status": "ready",
            "source": "text",
            "chunks": [
                {
                    "chunk_id": "cf1",
                    "page_number": 1,
                    "section": "Abstract",
                    "text": "FlashAttention reduces HBM memory reads for Transformer models.",
                }
            ],
            "created_at": "2026-01-01T00:00:00+00:00",
        }
    )

    async def mock_unavailable(*args, **kwargs):
        raise LLMUnavailableError("No API key configured")

    async def mock_empty_recall(*args, **kwargs):
        return []

    monkeypatch.setattr("app.services.query_service.llm_client.complete", mock_unavailable)
    monkeypatch.setattr("app.services.retrieval_service.recall_papers", mock_empty_recall)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/api/query/", json={"query": "How does FlashAttention help Transformers?"})
        assert resp.status_code == 200
        body = resp.json()
        assert "FlashAttention" in body["answer"]
        assert body["citations"][0]["paper_id"] == "p-fallback"


@pytest.mark.asyncio
async def test_rate_limiter_enforces_limit_and_retry_after():
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=30)
    ok1, _ = await limiter.check("127.0.0.1")
    ok2, _ = await limiter.check("127.0.0.1")
    ok3, retry_after = await limiter.check("127.0.0.1")
    assert ok1 is True
    assert ok2 is True
    assert ok3 is False
    assert retry_after >= 1


@pytest.mark.asyncio
async def test_health_endpoint_reflects_mongodb_status(fake_db):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ok = await client.get("/health")
        assert ok.status_code == 200
        assert ok.json()["status"] == "healthy"
        assert ok.json()["mongodb"] == "connected"

        fake_db.ping_ok = False
        degraded = await client.get("/health")
        assert degraded.status_code == 503
        assert degraded.json()["status"] == "degraded"
        assert degraded.json()["mongodb"] == "disconnected"
