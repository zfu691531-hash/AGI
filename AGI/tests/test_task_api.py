from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.router import router as api_router
from AGI.models.db.productivity import AGITask
from AGI.services.task_service import AGITaskService


def test_manual_create_is_scheduled_and_failure_requires_reason(monkeypatch):
    rows = []

    def save(task):
        task.task_uuid = task.task_uuid or f"task-{len(rows) + 1}"
        if task not in rows:
            rows.append(task)
        return 1

    def update(task, **changes):
        for key, value in changes.items():
            setattr(task, key, value)
        return True

    def find_by(cls, **filters):
        return [row for row in rows if all(getattr(row, key, None) == value for key, value in filters.items() if key not in {"limit", "offset", "order", "order_by"})]

    monkeypatch.setattr(AGITask, "save", save)
    monkeypatch.setattr(AGITask, "update", update)
    monkeypatch.setattr(AGITask, "find_by", classmethod(find_by))
    app = FastAPI()
    app.include_router(api_router)
    api = TestClient(app)

    created = api.post(
        "/agi/tasks",
        json={
            "title": "准备会议",
            "next_step": "确认参会人",
            "due_at": "2026-08-14T09:30:00+08:00",
        },
    ).json()["data"]
    assert created["status"] == "scheduled"
    assert created["metadata"]["next_step"] == "确认参会人"
    assert created["due_at"] == "2026-08-14T01:30:00Z"
    assert api.patch(f"/agi/tasks/{created['task_uuid']}", json={"status": "failed"}).status_code == 422
    assert api.patch(f"/agi/tasks/{created['task_uuid']}", json={"status": "failed", "failure_reason": "缺少会议时间"}).status_code == 200
