import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import feedback, generate, papers, query
from app.core.cognee_client import init_cognee, is_cognee_available
from app.core.config import settings
from app.core.llm_client import llm_client
from app.core.logging_config import request_id_ctx, setup_logging
from app.db.client import DatabaseUnavailableError, close_db, connect_db, ping_db

setup_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting ResearchMind backend")
    await connect_db()
    await init_cognee()
    yield
    await close_db()
    logger.info("ResearchMind backend shut down cleanly")


app = FastAPI(
    title="ResearchMind API",
    description="The Living Literature Review Agent — MongoDB + Cognee + Claude",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:12]
    token = request_id_ctx.set(req_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = req_id
        logger.info(
            "HTTP request completed",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            },
        )
        return response
    finally:
        request_id_ctx.reset(token)


@app.exception_handler(DatabaseUnavailableError)
async def database_unavailable_handler(request: Request, exc: DatabaseUnavailableError):
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc)},
    )


app.include_router(papers.router, prefix="/api")
app.include_router(query.router, prefix="/api")
app.include_router(feedback.router, prefix="/api")
app.include_router(generate.router, prefix="/api")


@app.get("/")
async def root():
    return {
        "name": "ResearchMind API",
        "version": "2.0.0",
        "status": "running",
        "description": "The Living Literature Review Agent powered by MongoDB, Cognee, and Claude",
        "llm_provider": llm_client.active_provider(),
        "cognee_available": is_cognee_available(),
    }


@app.get("/health")
async def health():
    db_ok = await ping_db()
    payload = {
        "status": "healthy" if db_ok else "degraded",
        "mongodb": "connected" if db_ok else "disconnected",
        "cognee": "enabled" if is_cognee_available() else "fallback_only",
        "llm_provider": llm_client.active_provider(),
    }
    return JSONResponse(status_code=200 if db_ok else 503, content=payload)
