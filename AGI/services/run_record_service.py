import json
import math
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
        # The persisted candidate query is executed once. Metrics, facets and the
        # filtered page are all derived from that same user-scoped result set.
        candidates = self.message_reader(user_id=user_id, session_uuid=session_uuid)
        scoped = [item for row in candidates if (item := self._project(row, user_id)) is not None]
        metrics = self._metrics(scoped)
        matching = [
            item for item in scoped
            if self._matches(item, status, attention, route, source, steps, query)
        ]
        ordered = self._sort(matching, sort)
        return {
            "items": ordered[offset:offset + limit],
            "total": len(ordered),
            "summary": metrics["summary"],
            "evaluation": metrics["evaluation"],
            "facets": {
                "routes": sorted(item["route"] for item in metrics["route_stats"]),
                "route_stats": metrics["route_stats"],
            },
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
    def _metrics(cls, items: list[dict]) -> dict:
        """Aggregate evaluation metrics in one pass without per-record reads."""
        summary = {
            "total": len(items),
            "success": 0,
            "failed": 0,
            "pending_confirmation": 0,
            "attention": 0,
        }
        durations: list[int] = []
        source_runs = 0
        step_runs = 0
        route_buckets: dict[str, dict[str, int]] = {}

        for item in items:
            status = item.get("status")
            if status in ("success", "failed", "pending_confirmation"):
                summary[status] += 1
            if status in cls.ATTENTION_STATUSES:
                summary["attention"] += 1
            duration = cls._duration(item)
            if duration is not None:
                durations.append(duration)
            runtime = item["runtime"]
            source_runs += bool(runtime.get("sources"))
            step_runs += bool(runtime.get("steps"))
            route = runtime.get("route")
            if not route:
                continue
            bucket = route_buckets.setdefault(str(route), {
                "count": 0,
                "success": 0,
                "failed": 0,
                "duration_total_ms": 0,
                "duration_sample_count": 0,
            })
            bucket["count"] += 1
            if status in ("success", "failed"):
                bucket[status] += 1
            if duration is not None:
                bucket["duration_total_ms"] += duration
                bucket["duration_sample_count"] += 1

        durations.sort()
        completed = summary["success"] + summary["failed"]
        evaluation = {
            **summary,
            "completed": completed,
            "success_rate": round(summary["success"] / completed, 4) if completed else None,
            "duration_sample_count": len(durations),
            "average_duration_ms": round(sum(durations) / len(durations)) if durations else None,
            "p95_duration_ms": durations[max(0, math.ceil(len(durations) * 0.95) - 1)] if durations else None,
            "source_runs": source_runs,
            "source_rate": round(source_runs / len(items), 4) if items else None,
            "step_runs": step_runs,
            "step_rate": round(step_runs / len(items), 4) if items else None,
        }
        route_stats = [{
            "route": route,
            "count": bucket["count"],
            "share": round(bucket["count"] / len(items), 4) if items else 0,
            "success": bucket["success"],
            "failed": bucket["failed"],
            "average_duration_ms": (
                round(bucket["duration_total_ms"] / bucket["duration_sample_count"])
                if bucket["duration_sample_count"] else None
            ),
            "duration_sample_count": bucket["duration_sample_count"],
        } for route, bucket in route_buckets.items()]
        route_stats.sort(key=lambda item: (-item["count"], item["route"]))
        return {
            "summary": summary,
            "evaluation": evaluation,
            "route_stats": route_stats,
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
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None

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
