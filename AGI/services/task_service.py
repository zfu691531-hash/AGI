import json
from datetime import datetime, timezone
from typing import Optional

from AGI.models.db.productivity import AGITask


VISIBLE_TASK_STATUSES = {"pending_confirmation", "in_progress", "scheduled", "completed", "failed"}
ALL_TASK_STATUSES = VISIBLE_TASK_STATUSES | {"dismissed"}
LEGACY_STATUS_MAP = {"open": "scheduled", "done": "completed"}
ALLOWED_TRANSITIONS = {
    "pending_confirmation": {"scheduled", "dismissed"},
    "scheduled": {"in_progress", "completed", "failed"},
    "in_progress": {"scheduled", "completed", "failed"},
    "completed": {"scheduled"},
    "failed": {"scheduled"},
}


class TaskTransitionError(ValueError):
    pass


class AGITaskService:
    def create_task(
        self,
        user_id: str,
        title: str,
        session_uuid: Optional[str] = None,
        source_text: Optional[str] = None,
        next_step: Optional[str] = None,
        due_at: Optional[datetime] = None,
    ) -> dict:
        task = AGITask(
            user_id=user_id,
            session_uuid=session_uuid,
            title=title[:255],
            source_text=source_text,
            status="scheduled",
            metadata_json=self._metadata(next_step=next_step, suggested_by="manual"),
            due_at=self._utc_naive(due_at),
        )
        task.save()
        return task.to_public_dict()

    def create_suggestion(
        self,
        user_id: str,
        title: str,
        session_uuid: Optional[str],
        source_text: str,
        source_message_uuid: Optional[str] = None,
    ) -> dict:
        task = AGITask(
            user_id=user_id,
            session_uuid=session_uuid,
            title=title[:255],
            source_text=source_text,
            status="pending_confirmation",
            metadata_json=self._metadata(
                suggested_by="chat",
                source_message_uuid=source_message_uuid,
            ),
        )
        task.save()
        return task.to_public_dict()

    def list_tasks(
        self,
        user_id: str,
        status: Optional[str] = None,
        include_dismissed: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        items = [item.to_public_dict() for item in AGITask.list_by_user(user_id=user_id, limit=limit + offset, offset=0)]
        if not include_dismissed:
            items = [item for item in items if item["status"] != "dismissed"]
        if status:
            items = [item for item in items if item["status"] == status]
        return items[offset : offset + limit]

    def update_task(
        self,
        user_id: str,
        task_uuid: str,
        status: str,
        next_step: Optional[str] = None,
        failure_reason: Optional[str] = None,
        due_at: Optional[datetime] = None,
    ) -> Optional[dict]:
        tasks = AGITask.find_by(user_id=user_id, task_uuid=task_uuid, limit=1)
        if not tasks:
            return None
        task = tasks[0]
        current_status = LEGACY_STATUS_MAP.get(task.status, task.status)
        if status not in ALL_TASK_STATUSES:
            raise TaskTransitionError("任务状态不受支持。")
        if status not in ALLOWED_TRANSITIONS.get(current_status, set()):
            raise TaskTransitionError("当前任务不能进行此状态变更。")
        if status == "failed" and not (failure_reason or "").strip():
            raise TaskTransitionError("标记失败前请填写失败原因。")

        metadata = task.metadata()
        if next_step is not None:
            value = next_step.strip()[:500]
            if value:
                metadata["next_step"] = value
            else:
                metadata.pop("next_step", None)
        if status == "failed":
            metadata["failure_reason"] = failure_reason.strip()[:1000]
        elif status == "scheduled":
            metadata.pop("failure_reason", None)
        changes = {"status": status, "metadata_json": json.dumps(metadata, ensure_ascii=False)}
        if status == "scheduled":
            normalized_due_at = self._utc_naive(due_at)
            if normalized_due_at is not None:
                changes["due_at"] = normalized_due_at
            elif task.due_at and task.due_at <= datetime.now(timezone.utc).replace(tzinfo=None):
                changes["due_at"] = None
            changes["triggered_at"] = None
        task.update(**changes)
        task.status = status
        task.metadata_json = json.dumps(metadata, ensure_ascii=False)
        for key in ("due_at", "triggered_at"):
            if key in changes:
                setattr(task, key, changes[key])
        return task.to_public_dict()

    def update_status(self, user_id: str, task_uuid: str, status: str) -> dict:
        return self.update_task(user_id=user_id, task_uuid=task_uuid, status=status) or {}

    def trigger_due_tasks(self, now: Optional[datetime] = None, limit: int = 50) -> list[str]:
        current = self._utc_naive(now) or datetime.now(timezone.utc).replace(tzinfo=None)
        return AGITask.claim_due_tasks(current, limit=limit)

    @staticmethod
    def _utc_naive(value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _metadata(
        next_step: Optional[str] = None,
        failure_reason: Optional[str] = None,
        suggested_by: str = "manual",
        source_message_uuid: Optional[str] = None,
    ) -> str:
        values = {"suggested_by": suggested_by}
        if next_step and next_step.strip():
            values["next_step"] = next_step.strip()[:500]
        if failure_reason and failure_reason.strip():
            values["failure_reason"] = failure_reason.strip()[:1000]
        if source_message_uuid:
            values["source_message_uuid"] = source_message_uuid
        return json.dumps(values, ensure_ascii=False)
