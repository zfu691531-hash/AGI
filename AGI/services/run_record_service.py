import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from AGI.models.db.message import AGIMessage


class RunRecordService:
    """Read-only projection of persisted Sophie assistant runtime metadata."""

    ATTENTION_STATUSES = {"failed", "pending_confirmation"}

    def __init__(
        self,
        message_reader: Callable[..., Any] = AGIMessage.list_runtime_candidates,
        request_reader: Callable[..., Any] = AGIMessage.preceding_user_message,
    ):
        self.message_reader = message_reader
        self.request_reader = request_reader

    def list_records(
        self,
        user_id: str,
        *,
        status: str | None,
        attention: bool | None,
        route: str | None,
        source: bool | None,
        steps: bool | None,
        session_uuid: str | None,
        query: str | None,
        sort: str,
        limit: int,
        offset: int,
    ) -> dict:
        candidates = self.message_reader(user_id=user_id, session_uuid=session_uuid)
        scoped = [item for row in candidates if (item := self._project(row, user_id)) is not None]
        matching = [
            item for item in scoped
            if self._matches(item, status, attention, route, source, steps, query)
        ]
        ordered = self._sort(matching, sort)
        routes = sorted({
            str(item["runtime"].get("route"))
            for item in scoped
            if item["runtime"].get("route")
        })
        return {
            "items": ordered[offset:offset + limit],
            "total": len(ordered),
            "summary": self._summary(scoped),
            "facets": {"routes": routes},
        }

    def get_record(self, user_id: str, message_uuid: str) -> dict | None:
        row = self.message_reader(user_id=user_id, message_uuid=message_uuid)
        record = self._project(row, user_id) if row is not None else None
        if record is None:
            return None
        request = self.request_reader(
            user_id=user_id,
            session_uuid=record["session_uuid"],
            message_id=record.get("id"),
        )
        if request is not None and request.user_id == user_id and request.role == "user":
            record["request"] = {
                "message_uuid": request.message_uuid,
                "content": request.content,
                "created_at": request.created_at,
            }
        return record

    @staticmethod
    def _project(row: AGIMessage | None, user_id: str) -> dict | None:
        if row is None:
            return None
        public = row.to_public_dict()
        runtime = public.get("runtime")
        if public.get("user_id") != user_id or public.get("role") != "assistant" or not isinstance(runtime, dict):
            return None
        return public

    @classmethod
    def _matches(
        cls,
        item: dict,
        status: str | None,
        attention: bool | None,
        route: str | None,
        source: bool | None,
        steps: bool | None,
        query: str | None,
    ) -> bool:
        runtime = item["runtime"]
        if status is not None and item.get("status") != status:
            return False
        if attention is not None and (item.get("status") in cls.ATTENTION_STATUSES) is not attention:
            return False
        if route is not None and runtime.get("route") != route:
            return False
        if source is not None and bool(runtime.get("sources")) is not source:
            return False
        if steps is not None and bool(runtime.get("steps")) is not steps:
            return False
        needle = (query or "").strip().casefold()
        if not needle:
            return True
        searchable = {
            "content": item.get("content"),
            "message_uuid": item.get("message_uuid"),
            "session_uuid": item.get("session_uuid"),
            "route": runtime.get("route"),
            "provider": runtime.get("provider"),
            "model": runtime.get("model"),
            "agent_name": runtime.get("agent_name"),
            "error": runtime.get("error"),
            "steps": runtime.get("steps"),
        }
        return needle in json.dumps(searchable, ensure_ascii=False, default=str).casefold()

    @classmethod
    def _summary(cls, items: list[dict]) -> dict[str, int]:
        success = sum(item.get("status") == "success" for item in items)
        failed = sum(item.get("status") == "failed" for item in items)
        pending = sum(item.get("status") == "pending_confirmation" for item in items)
        return {
            "total": len(items),
            "success": success,
            "failed": failed,
            "pending_confirmation": pending,
            "attention": failed + pending,
        }

    @classmethod
    def _sort(cls, items: list[dict], sort: str) -> list[dict]:
        if sort == "oldest":
            return sorted(items, key=cls._created_timestamp)
        if sort == "duration_desc":
            return sorted(
                items,
                key=lambda item: (
                    cls._duration(item) is None,
                    -(cls._duration(item) or 0),
                    -cls._created_timestamp(item),
                ),
            )
        if sort == "newest":
            return sorted(items, key=cls._created_timestamp, reverse=True)
        return sorted(
            items,
            key=lambda item: (
                item.get("status") not in cls.ATTENTION_STATUSES,
                -cls._created_timestamp(item),
            ),
        )

    @staticmethod
    def _duration(item: dict) -> int | None:
        value = item.get("duration_ms")
        if value is None:
            value = item["runtime"].get("duration_ms")
        return value if isinstance(value, int) else None

    @staticmethod
    def _created_timestamp(item: dict) -> float:
        value = item.get("created_at")
        if isinstance(value, datetime):
            return value.timestamp()
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
            except ValueError:
                return 0
        return 0
