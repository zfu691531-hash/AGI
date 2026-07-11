import uuid
from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGISession(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_sessions"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_sessions` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'Primary key',
      `session_uuid` VARCHAR(64) NOT NULL COMMENT 'Session UUID',
      `user_id` VARCHAR(64) NOT NULL COMMENT 'Base auth user ID',
      `title` VARCHAR(255) DEFAULT '新会话' COMMENT 'Session title',
      `summary` TEXT COMMENT 'Long-running session summary',
      `model_name` VARCHAR(100) COMMENT 'Default model',
      `status` VARCHAR(20) DEFAULT 'active' COMMENT 'active|archived|deleted',
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_session_uuid` (`session_uuid`),
      KEY `idx_user_updated` (`user_id`, `updated_at`),
      KEY `idx_status` (`status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI chat sessions';
    """

    id: Optional[int] = Field(None, description="Primary key")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    user_id: str = Field(..., description="User ID")
    title: Optional[str] = Field("新会话", description="Session title")
    summary: Optional[str] = Field(None, description="Session summary")
    model_name: Optional[str] = Field(None, description="Default model")
    status: str = Field("active", description="active|archived|deleted")
    created_at: Optional[datetime] = Field(None, description="Created time")
    updated_at: Optional[datetime] = Field(None, description="Updated time")

    @classmethod
    def create_for_user(cls, user_id: str, title: str = None, model_name: str = None):
        session = cls(
            session_uuid=uuid.uuid4().hex,
            user_id=user_id,
            title=title or "新会话",
            model_name=model_name,
        )
        session.save()
        return session

    @classmethod
    def get_user_session(cls, user_id: str, session_uuid: str):
        if not session_uuid:
            return None
        result = cls.find_by(user_id=user_id, session_uuid=session_uuid, limit=1)
        return result[0] if result else None

    @classmethod
    def list_by_user(cls, user_id: str, limit: int = 30, offset: int = 0):
        return cls.find_by(
            user_id=user_id,
            status="active",
            limit=limit,
            offset=offset,
            order_by="updated_at",
            order="DESC",
        )

