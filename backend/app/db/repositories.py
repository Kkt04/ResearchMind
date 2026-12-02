import re
from datetime import datetime, timezone
from typing import Any, Optional

from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.db.client import get_database


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PaperRepository:
    def __init__(self, db: Optional[AsyncDatabase] = None) -> None:
        self._db = db

    @property
    def collection(self):
        db = self._db if self._db is not None else get_database()
        return db["papers"]

    async def create(self, paper_doc: dict[str, Any]) -> dict[str, Any]:
        doc = {**paper_doc}
        await self.collection.insert_one(doc)
        doc.pop("_id", None)
        return doc

    async def get_by_id(self, paper_id: str, include_chunks: bool = True) -> Optional[dict[str, Any]]:
        projection = {"_id": 0}
        if not include_chunks:
            projection["chunks"] = 0
        return await self.collection.find_one({"id": paper_id}, projection)

    async def get_by_arxiv_id(self, arxiv_id: str) -> Optional[dict[str, Any]]:
        return await self.collection.find_one({"arxiv_id": arxiv_id}, {"_id": 0, "chunks": 0})

    async def update(self, paper_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        updates = {**updates, "updated_at": _now_iso()}
        return await self.collection.find_one_and_update(
            {"id": paper_id},
            {"$set": updates},
            projection={"_id": 0},
            return_document=True,
        )

    async def delete(self, paper_id: str) -> bool:
        result = await self.collection.delete_one({"id": paper_id})
        return result.deleted_count > 0

    async def list_papers(
        self,
        page: int = 1,
        limit: int = 20,
        status: Optional[str] = None,
        source: Optional[str] = None,
        search: Optional[str] = None,
        paper_ids: Optional[list[str]] = None,
        include_chunks: bool = False,
    ) -> tuple[list[dict[str, Any]], int]:
        query: dict[str, Any] = {}
        if status:
            query["status"] = status
        if source:
            query["source"] = source
        if paper_ids:
            query["id"] = {"$in": paper_ids}
        if search and search.strip():
            escaped = re.escape(search.strip())
            query["$or"] = [
                {"title": {"$regex": escaped, "$options": "i"}},
                {"authors": {"$regex": escaped, "$options": "i"}},
                {"abstract": {"$regex": escaped, "$options": "i"}},
                {"methodology": {"$regex": escaped, "$options": "i"}},
                {"tags": {"$regex": escaped, "$options": "i"}},
            ]

        projection = {"_id": 0}
        if not include_chunks:
            projection["chunks"] = 0

        total = await self.collection.count_documents(query)
        skip = max(0, (page - 1) * limit)
        cursor = (
            self.collection.find(query, projection)
            .sort("created_at", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        items = [doc async for doc in cursor]
        return items, total

    async def get_many_for_context(
        self,
        paper_ids: Optional[list[str]] = None,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"status": {"$ne": "failed"}}
        if paper_ids:
            query["id"] = {"$in": paper_ids}
        cursor = (
            self.collection.find(query, {"_id": 0})
            .sort([("rating", DESCENDING), ("created_at", DESCENDING)])
            .limit(limit)
        )
        return [doc async for doc in cursor]

    async def get_stats(self) -> dict[str, Any]:
        """Aggregate library statistics in MongoDB."""
        pipeline = [
            {
                "$facet": {
                    "total": [{"$count": "count"}],
                    "by_status": [{"$group": {"_id": "$status", "count": {"$sum": 1}}}],
                    "by_source": [{"$group": {"_id": "$source", "count": {"$sum": 1}}}],
                    "rating_stats": [
                        {"$match": {"rating": {"$ne": None}}},
                        {
                            "$group": {
                                "_id": None,
                                "avg_rating": {"$avg": "$rating"},
                                "rated_count": {"$sum": 1},
                            }
                        },
                    ],
                    "top_tags": [
                        {"$unwind": {"path": "$tags", "preserveNullAndEmptyArrays": False}},
                        {"$group": {"_id": "$tags", "count": {"$sum": 1}}},
                        {"$sort": {"count": -1}},
                        {"$limit": 10},
                    ],
                }
            }
        ]
        cursor = await self.collection.aggregate(pipeline)
        docs = [doc async for doc in cursor]
        if not docs:
            return {
                "total_papers": 0,
                "by_status": {},
                "by_source": {},
                "average_rating": None,
                "rated_count": 0,
                "top_tags": [],
            }
        facet = docs[0]
        total = facet["total"][0]["count"] if facet["total"] else 0
        by_status = {item["_id"]: item["count"] for item in facet["by_status"] if item.get("_id")}
        by_source = {item["_id"]: item["count"] for item in facet["by_source"] if item.get("_id")}
        rating_info = facet["rating_stats"][0] if facet["rating_stats"] else {}
        avg_rating = round(float(rating_info["avg_rating"]), 2) if rating_info.get("avg_rating") is not None else None
        rated_count = int(rating_info.get("rated_count", 0))
        top_tags = [{"tag": item["_id"], "count": item["count"]} for item in facet["top_tags"] if item.get("_id")]
        return {
            "total_papers": total,
            "by_status": by_status,
            "by_source": by_source,
            "average_rating": avg_rating,
            "rated_count": rated_count,
            "top_tags": top_tags,
        }


class JobRepository:
    def __init__(self, db: Optional[AsyncDatabase] = None) -> None:
        self._db = db

    @property
    def collection(self):
        db = self._db if self._db is not None else get_database()
        return db["ingestion_jobs"]

    async def create(self, job_doc: dict[str, Any]) -> dict[str, Any]:
        doc = {**job_doc}
        await self.collection.insert_one(doc)
        doc.pop("_id", None)
        return doc

    async def get_by_id(self, job_id: str) -> Optional[dict[str, Any]]:
        return await self.collection.find_one({"id": job_id}, {"_id": 0})

    async def update_status(
        self,
        job_id: str,
        status: str,
        progress: int,
        stage: str,
        error: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        now = _now_iso()
        updates: dict[str, Any] = {
            "status": status,
            "progress": progress,
            "stage": stage,
            "updated_at": now,
        }
        if error is not None:
            updates["error"] = error
        if status in ("completed", "failed"):
            updates["completed_at"] = now

        return await self.collection.find_one_and_update(
            {"id": job_id},
            {"$set": updates},
            projection={"_id": 0},
            return_document=True,
        )

    async def list_recent(self, limit: int = 20, status: Optional[str] = None) -> tuple[list[dict[str, Any]], int]:
        query: dict[str, Any] = {}
        if status:
            query["status"] = status
        total = await self.collection.count_documents(query)
        cursor = self.collection.find(query, {"_id": 0}).sort("created_at", DESCENDING).limit(limit)
        return [doc async for doc in cursor], total


class ConversationRepository:
    def __init__(self, db: Optional[AsyncDatabase] = None) -> None:
        self._db = db

    @property
    def collection(self):
        db = self._db if self._db is not None else get_database()
        return db["conversations"]

    async def create(self, conv_doc: dict[str, Any]) -> dict[str, Any]:
        doc = {**conv_doc}
        await self.collection.insert_one(doc)
        doc.pop("_id", None)
        return doc

    async def get_by_id(self, conversation_id: str) -> Optional[dict[str, Any]]:
        return await self.collection.find_one({"id": conversation_id}, {"_id": 0})

    async def append_messages(
        self,
        conversation_id: str,
        messages: list[dict[str, Any]],
        title: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        update_op: dict[str, Any] = {
            "$push": {"messages": {"$each": messages}},
            "$set": {"updated_at": _now_iso()},
        }
        if title:
            update_op["$set"]["title"] = title
        return await self.collection.find_one_and_update(
            {"id": conversation_id},
            update_op,
            projection={"_id": 0},
            return_document=True,
        )

    async def list_conversations(self, page: int = 1, limit: int = 20) -> tuple[list[dict[str, Any]], int]:
        total = await self.collection.count_documents({})
        skip = max(0, (page - 1) * limit)
        pipeline = [
            {"$sort": {"updated_at": -1}},
            {"$skip": skip},
            {"$limit": limit},
            {
                "$project": {
                    "_id": 0,
                    "id": 1,
                    "title": 1,
                    "mode": 1,
                    "created_at": 1,
                    "updated_at": 1,
                    "message_count": {"$size": {"$ifNull": ["$messages", []]}},
                }
            },
        ]
        cursor = await self.collection.aggregate(pipeline)
        items = [doc async for doc in cursor]
        return items, total

    async def delete(self, conversation_id: str) -> bool:
        result = await self.collection.delete_one({"id": conversation_id})
        return result.deleted_count > 0


class ReviewRepository:
    def __init__(self, db: Optional[AsyncDatabase] = None) -> None:
        self._db = db

    @property
    def collection(self):
        db = self._db if self._db is not None else get_database()
        return db["reviews"]

    async def create(self, review_doc: dict[str, Any]) -> dict[str, Any]:
        doc = {**review_doc}
        await self.collection.insert_one(doc)
        doc.pop("_id", None)
        return doc

    async def get_by_id(self, review_id: str) -> Optional[dict[str, Any]]:
        return await self.collection.find_one({"id": review_id}, {"_id": 0})

    async def list_reviews(self, page: int = 1, limit: int = 20) -> tuple[list[dict[str, Any]], int]:
        total = await self.collection.count_documents({})
        skip = max(0, (page - 1) * limit)
        cursor = (
            self.collection.find({}, {"_id": 0})
            .sort("generated_at", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        return [doc async for doc in cursor], total

    async def delete(self, review_id: str) -> bool:
        result = await self.collection.delete_one({"id": review_id})
        return result.deleted_count > 0
