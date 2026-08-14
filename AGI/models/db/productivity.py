import json
import uuid
from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGINote(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_notes"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_notes` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `note_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64),
      `message_uuid` VARCHAR(64),
      `title` VARCHAR(255) NOT NULL,
      `content` MEDIUMTEXT NOT NULL,
      `source_type` VARCHAR(30) DEFAULT 'manual',
      `metadata_json` MEDIUMTEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_note_uuid` (`note_uuid`),
      KEY `idx_user_created` (`user_id`, `created_at`),
      KEY `idx_session_created` (`session_uuid`, `created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI user notes';
    """

    id: Optional[int] = Field(None, description="Primary key")
    note_uuid: Optional[str] = Field(None, description="Note UUID")
    user_id: str = Field(..., description="User ID")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    message_uuid: Optional[str] = Field(None, description="Message UUID")
    title: str = Field(..., description="Title")
    content: str = Field(..., description="Content")
    source_type: str = Field("manual", description="manual|chat|skill")
    metadata_json: Optional[str] = Field(None, description="Metadata JSON")
    created_at: Optional[datetime] = Field(None, description="Created time")
    updated_at: Optional[datetime] = Field(None, description="Updated time")

    def save(self) -> int:
        if not self.note_uuid:
            self.note_uuid = uuid.uuid4().hex
        return super().save()

    @classmethod
    def list_by_user(cls, user_id: str, limit: int = 50, offset: int = 0):
        return cls.find_by(user_id=user_id, limit=limit, offset=offset, order_by="created_at", order="DESC")


class AGITask(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_tasks"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_tasks` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `task_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64),
      `title` VARCHAR(255) NOT NULL,
      `status` VARCHAR(20) DEFAULT 'open',
      `source_text` MEDIUMTEXT,
      `metadata_json` MEDIUMTEXT,
      `due_at` DATETIME,
      `triggered_at` DATETIME,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_task_uuid` (`task_uuid`),
      KEY `idx_user_status` (`user_id`, `status`),
      KEY `idx_task_due` (`status`, `due_at`, `triggered_at`),
      KEY `idx_session_created` (`session_uuid`, `created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI lightweight tasks';
    """

    id: Optional[int] = Field(None, description="Primary key")
    task_uuid: Optional[str] = Field(None, description="Task UUID")
    user_id: str = Field(..., description="User ID")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    title: str = Field(..., description="Title")
    status: str = Field("open", description="open|done")
    source_text: Optional[str] = Field(None, description="Source text")
    metadata_json: Optional[str] = Field(None, description="Metadata JSON")
    due_at: Optional[datetime] = Field(None, description="UTC time for automatic activation")
    triggered_at: Optional[datetime] = Field(None, description="UTC time when automation activated")
    created_at: Optional[datetime] = Field(None, description="Created time")
    updated_at: Optional[datetime] = Field(None, description="Updated time")

    def save(self) -> int:
        if not self.task_uuid:
            self.task_uuid = uuid.uuid4().hex
        return super().save()

    def metadata(self) -> dict:
        try:
            value = json.loads(self.metadata_json or "{}")
        except (TypeError, ValueError):
            value = {}
        if not isinstance(value, dict):
            value = {}
        return {
            key: value[key]
            for key in ("next_step", "failure_reason", "suggested_by", "source_message_uuid")
            if isinstance(value.get(key), str) and value[key]
        }

    def to_public_dict(self) -> dict:
        status = {"open": "scheduled", "done": "completed"}.get(self.status, self.status)
        metadata = self.metadata()
        defaults = {
            "pending_confirmation": "确认后再安排此任务。",
            "scheduled": "选择“开始处理”后更新状态。",
            "in_progress": "完成后标记已完成，或标记失败。",
            "completed": "如需继续，请重新安排。",
            "failed": "修改下一步后重新安排。",
        }
        if status in defaults and "next_step" not in metadata:
            metadata["next_step"] = defaults[status]
        metadata.setdefault("suggested_by", "manual")
        return {
            "task_uuid": self.task_uuid,
            "title": self.title,
            "status": status,
            "session_uuid": self.session_uuid,
            "source_text": self.source_text,
            "metadata": metadata,
            "due_at": f"{self.due_at.isoformat()}Z" if self.due_at else None,
            "triggered_at": f"{self.triggered_at.isoformat()}Z" if self.triggered_at else None,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def list_by_user(cls, user_id: str, status: Optional[str] = None, limit: int = 50, offset: int = 0):
        filters = {"user_id": user_id}
        if status:
            filters["status"] = status
        return cls.find_by(limit=limit, offset=offset, order_by="created_at", order="DESC", **filters)

    @classmethod
    def ensure_schema_compatibility(cls) -> bool:
        """Expand task storage for durable, restart-safe time triggers."""
        db = cls.get_db_connection()
        if db is None:
            return False
        columns = db.execute("SHOW COLUMNS FROM agi_tasks")
        names = {row.get("Field") for row in columns}
        additions = (
            ("due_at", "ALTER TABLE agi_tasks ADD COLUMN due_at DATETIME AFTER metadata_json"),
            ("triggered_at", "ALTER TABLE agi_tasks ADD COLUMN triggered_at DATETIME AFTER due_at"),
        )
        for name, sql in additions:
            if name not in names and db.execute(sql) == -1:
                return False
        indexes = db.execute("SHOW INDEX FROM agi_tasks")
        if not any(row.get("Key_name") == "idx_task_due" for row in indexes):
            if db.execute(
                "ALTER TABLE agi_tasks ADD INDEX idx_task_due (status, due_at, triggered_at)"
            ) == -1:
                return False
        return True

    @classmethod
    def claim_due_tasks(cls, now: datetime, limit: int = 50) -> list[str]:
        """Atomically activate tasks whose persisted UTC deadline has arrived."""
        db = cls.get_db_connection()
        if db is None:
            return []
        rows = db.execute(
            "SELECT task_uuid FROM agi_tasks "
            "WHERE status = %s AND due_at IS NOT NULL AND due_at <= %s "
            "AND triggered_at IS NULL ORDER BY due_at ASC LIMIT %s",
            ("scheduled", now, limit),
        )
        claimed: list[str] = []
        for row in rows:
            task_uuid = row.get("task_uuid")
            if not isinstance(task_uuid, str):
                continue
            affected = db.execute(
                "UPDATE agi_tasks SET status = %s, triggered_at = %s "
                "WHERE task_uuid = %s AND status = %s AND triggered_at IS NULL",
                ("in_progress", now, task_uuid, "scheduled"),
            )
            if affected == 1:
                claimed.append(task_uuid)
        return claimed
