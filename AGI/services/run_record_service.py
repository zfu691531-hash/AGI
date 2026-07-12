from collections.abc import Callable
from typing import Any

from AGI.models.db.message import AGIMessage


class RunRecordService:
    """Read-only projection of persisted Sophie assistant runtime metadata."""

    def __init__(self, message_reader: Callable[..., Any] = AGIMessage.list_runtime_candidates):
        self.message_reader = message_reader

    def list_records(
        self,
        user_id: str,
        *,
        status: str | None,
        route: str | None,
        source: bool | None,
        steps: bool | None,
        session_uuid: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[dict], int]:
        candidates = self.message_reader(user_id=user_id, session_uuid=session_uuid)
        items = [self._project(row, user_id) for row in candidates]
        matching = [item for item in items if item is not None and self._matches(item, status, route, source, steps)]
        return matching[offset:offset + limit], len(matching)

    def get_record(self, user_id: str, message_uuid: str) -> dict | None:
        row = self.message_reader(user_id=user_id, message_uuid=message_uuid)
        return self._project(row, user_id) if row is not None else None

    @staticmethod
    def _project(row: AGIMessage | None, user_id: str) -> dict | None:
        if row is None:
            return None
        public = row.to_public_dict()
        runtime = public.get("runtime")
        if public.get("user_id") != user_id or public.get("role") != "assistant" or not isinstance(runtime, dict):
            return None
        return public

    @staticmethod
    def _matches(item: dict, status: str | None, route: str | None, source: bool | None, steps: bool | None) -> bool:
        runtime = item["runtime"]
        if status is not None and item.get("status") != status:
            return False
        if route is not None and runtime.get("route") != route:
            return False
        if source is not None and bool(runtime.get("sources")) is not source:
            return False
        return steps is None or bool(runtime.get("steps")) is steps
