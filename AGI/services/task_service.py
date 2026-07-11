from typing import Optional

from AGI.models.db.productivity import AGITask


class AGITaskService:
    def create_task(
        self,
        user_id: str,
        title: str,
        session_uuid: Optional[str] = None,
        source_text: Optional[str] = None,
    ) -> dict:
        task = AGITask(
            user_id=user_id,
            session_uuid=session_uuid,
            title=title[:255],
            source_text=source_text,
            status="open",
        )
        task.save()
        return task.to_dict()

    def list_tasks(self, user_id: str, status: Optional[str] = None, limit: int = 50, offset: int = 0) -> list[dict]:
        return [
            item.to_dict()
            for item in AGITask.list_by_user(user_id=user_id, status=status, limit=limit, offset=offset)
        ]

    def update_status(self, user_id: str, task_uuid: str, status: str) -> dict:
        tasks = AGITask.find_by(user_id=user_id, task_uuid=task_uuid, limit=1)
        if not tasks:
            return {}
        task = tasks[0]
        task.update(status=status)
        task.status = status
        return task.to_dict()
