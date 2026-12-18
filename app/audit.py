import logging
from datetime import UTC, datetime
from typing import Any, Protocol

from fastapi import Request
from pymongo.asynchronous.collection import AsyncCollection

log = logging.getLogger(__name__)


class AuditLog(Protocol):
    async def record(
        self, user_id: int, action: str, resource_id: int | None = None, details: dict | None = None
    ) -> None: ...
    async def list_for_user(self, user_id: int, limit: int = 50) -> list[dict[str, Any]]: ...


class MongoAuditLog:
    """Append-only audit trail in MongoDB: schemaless, write-heavy, queried by user + time."""

    def __init__(self, collection: AsyncCollection):
        self.collection = collection

    async def ensure_indexes(self) -> None:
        await self.collection.create_index([("user_id", 1), ("timestamp", -1)])

    async def record(
        self, user_id: int, action: str, resource_id: int | None = None, details: dict | None = None
    ) -> None:
        doc = {
            "user_id": user_id,
            "action": action,
            "resource_id": resource_id,
            "details": details or {},
            "timestamp": datetime.now(UTC),
        }
        try:
            await self.collection.insert_one(doc)
        except Exception:
            log.warning("audit write failed for %s", action, exc_info=True)

    async def list_for_user(self, user_id: int, limit: int = 50) -> list[dict[str, Any]]:
        cursor = self.collection.find({"user_id": user_id}, {"_id": 0}).sort("timestamp", -1).limit(limit)
        return await cursor.to_list(length=limit)


def get_audit(request: Request) -> AuditLog:
    return request.app.state.audit
