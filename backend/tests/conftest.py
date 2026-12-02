import copy
import re
from typing import Any, Optional

import pytest

from app.core.cache import query_cache
from app.core.rate_limiter import rate_limiter
from app.db.client import set_database_for_testing


def _match_filter(doc: dict[str, Any], filt: dict[str, Any]) -> bool:
    for key, val in (filt or {}).items():
        if key == "$or":
            if not any(_match_filter(doc, sub) for sub in val):
                return False
            continue
        doc_val = doc.get(key)
        if isinstance(val, dict):
            if "$in" in val:
                if doc_val not in val["$in"]:
                    return False
            if "$ne" in val:
                if doc_val == val["$ne"]:
                    return False
            if "$regex" in val:
                flags = re.IGNORECASE if "i" in val.get("$options", "") else 0
                pattern = val["$regex"]
                if isinstance(doc_val, list):
                    if not any(re.search(pattern, str(item), flags) for item in doc_val):
                        return False
                elif doc_val is None or not re.search(pattern, str(doc_val), flags):
                    return False
            if "$type" in val:
                if val["$type"] == "string" and not isinstance(doc_val, str):
                    return False
        else:
            if doc_val != val:
                return False
    return True


def _apply_projection(doc: dict[str, Any], projection: Optional[dict[str, int]]) -> dict[str, Any]:
    out = copy.deepcopy(doc)
    if not projection:
        return out
    includes = {k for k, v in projection.items() if v == 1}
    excludes = {k for k, v in projection.items() if v == 0}
    if includes:
        out = {k: out[k] for k in includes if k in out}
    for k in excludes:
        out.pop(k, None)
    return out


class FakeCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs
        self._idx = 0

    def sort(self, key_or_list, direction: int = 1):
        specs = key_or_list if isinstance(key_or_list, list) else [(key_or_list, direction)]
        for field, order in reversed(specs):
            self._docs.sort(
                key=lambda d: (d.get(field) is None, d.get(field) if d.get(field) is not None else ""),
                reverse=(order == -1),
            )
        return self

    def skip(self, n: int):
        self._docs = self._docs[n:]
        return self

    def limit(self, n: int):
        self._docs = self._docs[:n]
        return self

    def __aiter__(self):
        self._idx = 0
        return self

    async def __anext__(self):
        if self._idx >= len(self._docs):
            raise StopAsyncIteration
        item = self._docs[self._idx]
        self._idx += 1
        return item


class FakeDeleteResult:
    def __init__(self, count: int) -> None:
        self.deleted_count = count


class FakeCollection:
    def __init__(self, name: str) -> None:
        self.name = name
        self._docs: list[dict[str, Any]] = []

    async def create_index(self, *args, **kwargs):
        return "mock_index"

    async def insert_one(self, doc: dict[str, Any]):
        stored = copy.deepcopy(doc)
        stored.setdefault("_id", stored.get("id", str(len(self._docs) + 1)))
        self._docs.append(stored)
        return stored

    async def find_one(self, filt: dict[str, Any], projection: Optional[dict[str, int]] = None):
        for doc in self._docs:
            if _match_filter(doc, filt):
                return _apply_projection(doc, projection)
        return None

    async def find_one_and_update(
        self,
        filt: dict[str, Any],
        update: dict[str, Any],
        projection: Optional[dict[str, int]] = None,
        return_document: bool = True,
    ):
        for doc in self._docs:
            if _match_filter(doc, filt):
                if "$set" in update:
                    for k, v in update["$set"].items():
                        doc[k] = copy.deepcopy(v)
                if "$push" in update:
                    for k, v in update["$push"].items():
                        arr = doc.setdefault(k, [])
                        if isinstance(v, dict) and "$each" in v:
                            arr.extend(copy.deepcopy(v["$each"]))
                        else:
                            arr.append(copy.deepcopy(v))
                return _apply_projection(doc, projection)
        return None

    async def delete_one(self, filt: dict[str, Any]):
        for i, doc in enumerate(self._docs):
            if _match_filter(doc, filt):
                self._docs.pop(i)
                return FakeDeleteResult(1)
        return FakeDeleteResult(0)

    async def count_documents(self, filt: dict[str, Any]) -> int:
        return sum(1 for doc in self._docs if _match_filter(doc, filt))

    def find(self, filt: Optional[dict[str, Any]] = None, projection: Optional[dict[str, int]] = None):
        matched = [
            _apply_projection(doc, projection)
            for doc in self._docs
            if _match_filter(doc, filt or {})
        ]
        return FakeCursor(matched)

    async def aggregate(self, pipeline: list[dict[str, Any]]):
        docs = [copy.deepcopy(d) for d in self._docs]
        # Handle $facet stats pipeline (papers) and $sort/$skip/$limit/$project (conversations)
        if pipeline and "$facet" in pipeline[0]:
            by_status: dict[str, int] = {}
            by_source: dict[str, int] = {}
            ratings: list[float] = []
            tag_counts: dict[str, int] = {}
            for d in docs:
                if d.get("status"):
                    by_status[d["status"]] = by_status.get(d["status"], 0) + 1
                if d.get("source"):
                    by_source[d["source"]] = by_source.get(d["source"], 0) + 1
                if d.get("rating") is not None:
                    ratings.append(float(d["rating"]))
                for t in d.get("tags") or []:
                    tag_counts[t] = tag_counts.get(t, 0) + 1
            facet_res = {
                "total": [{"count": len(docs)}] if docs else [],
                "by_status": [{"_id": k, "count": v} for k, v in by_status.items()],
                "by_source": [{"_id": k, "count": v} for k, v in by_source.items()],
                "rating_stats": (
                    [{"_id": None, "avg_rating": sum(ratings) / len(ratings), "rated_count": len(ratings)}]
                    if ratings
                    else []
                ),
                "top_tags": [
                    {"_id": k, "count": v}
                    for k, v in sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:10]
                ],
            }
            return FakeCursor([facet_res])

        for stage in pipeline:
            if "$sort" in stage:
                for field, order in reversed(list(stage["$sort"].items())):
                    docs.sort(key=lambda d: d.get(field, ""), reverse=(order == -1))
            elif "$skip" in stage:
                docs = docs[stage["$skip"] :]
            elif "$limit" in stage:
                docs = docs[: stage["$limit"]]
            elif "$project" in stage:
                proj = stage["$project"]
                projected = []
                for d in docs:
                    item = {}
                    for k, rule in proj.items():
                        if k == "_id" and rule == 0:
                            continue
                        if rule == 1 and k in d:
                            item[k] = d[k]
                        elif isinstance(rule, dict) and "$size" in rule:
                            item[k] = len(d.get("messages") or [])
                    projected.append(item)
                docs = projected
        return FakeCursor(docs)


class FakeAsyncDatabase:
    def __init__(self) -> None:
        self._collections: dict[str, FakeCollection] = {}
        self.ping_ok = True

    def __getitem__(self, name: str) -> FakeCollection:
        if name not in self._collections:
            self._collections[name] = FakeCollection(name)
        return self._collections[name]

    async def command(self, cmd: str):
        if not self.ping_ok:
            from pymongo.errors import PyMongoError
            raise PyMongoError("Simulated MongoDB outage")
        return {"ok": 1}


@pytest.fixture
async def fake_db(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.cognee_enabled", False)
    db = FakeAsyncDatabase()
    set_database_for_testing(db)
    await query_cache.invalidate_all()
    await rate_limiter.reset()
    yield db
    set_database_for_testing(None)
