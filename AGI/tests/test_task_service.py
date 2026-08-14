import json
from datetime import datetime, timedelta, timezone

import pytest

from AGI.models.db.productivity import AGITask
from AGI.services.task_service import AGITaskService


def memory_task_store(monkeypatch, rows=()):
    stored = list(rows)

    def save(task):
        if not task.task_uuid:
            task.task_uuid = f"task-{len(stored) + 1}"
        if task not in stored:
            stored.append(task)
        return 1

    def update(task, **changes):
        for key, value in changes.items():
            setattr(task, key, value)
        return True

    def find_by(cls, **filters):
        ignored = {"limit", "offset", "order_by", "order"}
        return [
            task for task in stored
            if all(getattr(task, key, None) == value for key, value in filters.items() if key not in ignored)
        ][: filters.get("limit")]

    monkeypatch.setattr(AGITask, "save", save)
    monkeypatch.setattr(AGITask, "update", update)
    monkeypatch.setattr(AGITask, "find_by", classmethod(find_by))
    return AGITaskService(), stored


def test_manual_task_is_scheduled_with_safe_metadata(monkeypatch):
    service, stored = memory_task_store(monkeypatch)

    task = service.create_task("local-user", "整理报价", next_step="周一查看客户回复")

    assert task["status"] == "scheduled"
    assert task["metadata"] == {"next_step": "周一查看客户回复", "suggested_by": "manual"}
    assert stored[0].status == "scheduled"
    assert json.loads(stored[0].metadata_json) == task["metadata"]


def test_timed_task_is_stored_in_utc_and_exposed_with_timezone(monkeypatch):
    service, stored = memory_task_store(monkeypatch)
    due_at = datetime(2026, 8, 14, 9, 30, tzinfo=timezone(timedelta(hours=8)))

    task = service.create_task("local-user", "定时整理日报", due_at=due_at)

    assert stored[0].due_at == datetime(2026, 8, 14, 1, 30)
    assert task["due_at"] == "2026-08-14T01:30:00Z"


def test_due_task_trigger_delegates_to_atomic_model_claim(monkeypatch):
    observed = {}

    def claim(cls, now, limit=50):
        observed.update(now=now, limit=limit)
        return ["task-due"]

    monkeypatch.setattr(AGITask, "claim_due_tasks", classmethod(claim))

    triggered = AGITaskService().trigger_due_tasks(
        datetime(2026, 8, 14, 9, 30, tzinfo=timezone(timedelta(hours=8))),
        limit=3,
    )

    assert triggered == ["task-due"]
    assert observed == {"now": datetime(2026, 8, 14, 1, 30), "limit": 3}


def test_chat_suggestion_requires_confirmation_before_becoming_scheduled(monkeypatch):
    service, _ = memory_task_store(monkeypatch)

    suggestion = service.create_suggestion("local-user", "整理 AI 新闻", "session-1", "待办：整理 AI 新闻", "message-1")

    assert suggestion["status"] == "pending_confirmation"
    confirmed = service.update_task("local-user", suggestion["task_uuid"], "scheduled")
    assert confirmed["status"] == "scheduled"


def test_failed_task_requires_reason_and_reschedule_clears_it(monkeypatch):
    service, _ = memory_task_store(monkeypatch)
    task = service.create_task("local-user", "准备材料")

    with pytest.raises(Exception, match="失败原因"):
        service.update_task("local-user", task["task_uuid"], "failed")

    failed = service.update_task("local-user", task["task_uuid"], "failed", failure_reason="文件尚未准备好")
    rescheduled = service.update_task("local-user", task["task_uuid"], "scheduled", next_step="明天补齐文件")

    assert failed["metadata"]["failure_reason"] == "文件尚未准备好"
    assert "failure_reason" not in rescheduled["metadata"]
    assert rescheduled["metadata"]["next_step"] == "明天补齐文件"


def test_legacy_statuses_are_mapped_and_dismissed_is_hidden(monkeypatch):
    rows = [
        AGITask(task_uuid="old", user_id="local-user", title="旧待办", status="open"),
        AGITask(task_uuid="done", user_id="local-user", title="已完成待办", status="done"),
        AGITask(task_uuid="dismissed", user_id="local-user", title="忽略建议", status="dismissed"),
    ]
    service, _ = memory_task_store(monkeypatch, rows)

    tasks = service.list_tasks("local-user")

    assert [task["status"] for task in tasks] == ["scheduled", "completed"]
