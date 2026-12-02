import logging
from typing import Optional

from pymongo import ASCENDING, DESCENDING, TEXT, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: Optional[AsyncMongoClient] = None
_db: Optional[AsyncDatabase] = None


class DatabaseUnavailableError(RuntimeError):
    """Raised when MongoDB cannot be reached or is not initialized."""


async def connect_db() -> Optional[AsyncDatabase]:
    """Initialize AsyncMongoClient, verify connectivity, and create indexes."""
    global _client, _db
    try:
        _client = AsyncMongoClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=settings.mongodb_server_selection_timeout_ms,
            connectTimeoutMS=settings.mongodb_connect_timeout_ms,
        )
        await _client.admin.command("ping")
        _db = _client[settings.mongodb_db_name]
        await ensure_indexes(_db)
        logger.info(
            "Connected to MongoDB and ensured indexes",
            extra={"extra_fields": {"database": settings.mongodb_db_name}},
        )
        return _db
    except PyMongoError as exc:
        logger.error(
            "Failed to connect to MongoDB",
            extra={"extra_fields": {"database": settings.mongodb_db_name, "error": str(exc)}},
        )
        _db = None
        return None


async def close_db() -> None:
    """Gracefully close MongoDB connections on application shutdown."""
    global _client, _db
    if _client is not None:
        await _client.close()
        _client = None
        _db = None
        logger.info("MongoDB connection closed")


def set_database_for_testing(db: Optional[AsyncDatabase]) -> None:
    """Inject a test AsyncDatabase instance (used by pytest fixtures)."""
    global _db
    _db = db


def get_database() -> AsyncDatabase:
    if _db is None:
        raise DatabaseUnavailableError(
            "MongoDB connection is not initialized. Check MONGODB_URI and ensure MongoDB is running."
        )
    return _db


async def ping_db() -> bool:
    if _db is None:
        return False
    try:
        await _db.command("ping")
        return True
    except PyMongoError:
        return False


async def ensure_indexes(db: AsyncDatabase) -> None:
    """Create indexes idempotently across all application collections."""
    papers = db["papers"]
    await papers.create_index([("id", ASCENDING)], unique=True, name="idx_papers_id_unique")
    await papers.create_index([("status", ASCENDING), ("created_at", DESCENDING)], name="idx_papers_status_created")
    await papers.create_index([("source", ASCENDING), ("created_at", DESCENDING)], name="idx_papers_source_created")
    await papers.create_index(
        [("arxiv_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"arxiv_id": {"$type": "string"}},
        name="idx_papers_arxiv_unique",
    )
    await papers.create_index([("rating", DESCENDING), ("created_at", DESCENDING)], name="idx_papers_rating_created")
    await papers.create_index(
        [
            ("title", TEXT),
            ("authors", TEXT),
            ("abstract", TEXT),
            ("methodology", TEXT),
            ("key_findings", TEXT),
        ],
        name="idx_papers_fulltext",
        default_language="english",
    )

    jobs = db["ingestion_jobs"]
    await jobs.create_index([("id", ASCENDING)], unique=True, name="idx_jobs_id_unique")
    await jobs.create_index([("paper_id", ASCENDING), ("created_at", DESCENDING)], name="idx_jobs_paper_created")
    await jobs.create_index([("status", ASCENDING), ("updated_at", DESCENDING)], name="idx_jobs_status_updated")

    conversations = db["conversations"]
    await conversations.create_index([("id", ASCENDING)], unique=True, name="idx_conversations_id_unique")
    await conversations.create_index([("updated_at", DESCENDING)], name="idx_conversations_updated")

    reviews = db["reviews"]
    await reviews.create_index([("id", ASCENDING)], unique=True, name="idx_reviews_id_unique")
    await reviews.create_index([("generated_at", DESCENDING), ("title", ASCENDING)], name="idx_reviews_generated_title")
