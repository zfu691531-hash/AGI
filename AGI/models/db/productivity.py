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
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_task_uuid` (`task_uuid`),
      KEY `idx_user_status` (`user_id`, `status`),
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
    created_at: Optional[datetime] = Field(None, description="Created time")
    updated_at: Optional[datetime] = Field(None, description="Updated time")

    def save(self) -> int:
        if not self.task_uuid:
            self.task_uuid = uuid.uuid4().hex
        return super().save()

    @classmethod
    def list_by_user(cls, user_id: str, status: Optional[str] = None, limit: int = 50, offset: int = 0):
        filters = {"user_id": user_id}
        if status:
            filters["status"] = status
        return cls.find_by(limit=limit, offset=offset, order_by="created_at", order="DESC", **filters)
