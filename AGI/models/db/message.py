import json
import uuid
from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGIMessage(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_messages"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_messages` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `message_uuid` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `role` VARCHAR(20) NOT NULL COMMENT 'system|user|assistant|tool',
      `content` MEDIUMTEXT NOT NULL,
      `content_type` VARCHAR(30) DEFAULT 'text',
      `model_name` VARCHAR(100),
      `metadata_json` MEDIUMTEXT,
      `status` VARCHAR(20) DEFAULT 'success',
      `duration_ms` INT UNSIGNED,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_message_uuid` (`message_uuid`),
      KEY `idx_session_created` (`session_uuid`, `created_at`),
      KEY `idx_user_created` (`user_id`, `created_at`),
      KEY `idx_role` (`role`),
      KEY `idx_status` (`status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI chat messages';
    """

    id: Optional[int] = Field(None, description="Primary key")
    message_uuid: Optional[str] = Field(None, description="Message UUID")
    session_uuid: str = Field(..., description="Session UUID")
    user_id: str = Field(..., description="User ID")
    role: str = Field(..., description="Message role")
    content: str = Field(..., description="Message content")
    content_type: str = Field("text", description="text|image|drawing")
    model_name: Optional[str] = Field(None, description="Model name")
    metadata_json: Optional[str] = Field(None, description="Metadata JSON")
    status: str = Field("success", description="success|failed")
    duration_ms: Optional[int] = Field(None, description="Duration ms")
    created_at: Optional[datetime] = Field(None, description="Created time")

    def save(self) -> int:
        if not self.message_uuid:
            self.message_uuid = uuid.uuid4().hex
        return super().save()

    def to_public_dict(self) -> dict:
        data = self.to_dict()
        try:
            data["runtime"] = json.loads(self.metadata_json) if self.metadata_json else None
        except (TypeError, json.JSONDecodeError):
            data["runtime"] = None
        data.pop("metadata_json", None)
        return data

    @classmethod
    def list_by_session(cls, user_id: str, session_uuid: str, limit: int = 100, offset: int = 0):
        return cls.find_by(
            user_id=user_id,
            session_uuid=session_uuid,
            limit=limit,
            offset=offset,
            order_by="created_at",
            order="ASC",
        )

    @classmethod
    def recent_by_session(cls, user_id: str, session_uuid: str, limit: int = 12):
        rows = cls.find_by(
            user_id=user_id,
            session_uuid=session_uuid,
            limit=limit,
            order_by="created_at",
            order="DESC",
        )
        rows.reverse()
        return rows

    @classmethod
    def list_runtime_candidates(
        cls,
        user_id: str,
        session_uuid: str | None = None,
        message_uuid: str | None = None,
    ):
        """Return only this user's persisted assistant messages with runtime metadata."""
        try:
            cls._ensure_table_exists()
            db = cls.get_db_connection()
            if db is None:
                return [] if message_uuid is None else None
            clauses = ["user_id = %s", "role = %s", "metadata_json IS NOT NULL"]
            params: list[str] = [user_id, "assistant"]
            if session_uuid is not None:
                clauses.append("session_uuid = %s")
                params.append(session_uuid)
            if message_uuid is not None:
                clauses.append("message_uuid = %s")
                params.append(message_uuid)
            sql = f"SELECT * FROM {cls.get_table_name_with_db()} WHERE {' AND '.join(clauses)} ORDER BY created_at DESC"
            if message_uuid is not None:
                rows = db.execute(sql, tuple(params))
                return cls(**rows[0]) if rows else None
            return [cls(**row) for row in db.execute(sql, tuple(params))]
        except Exception:
            return [] if message_uuid is None else None

    @classmethod
    def preceding_user_message(cls, user_id: str, session_uuid: str, message_id: int | None):
        """Return the user request immediately preceding a persisted assistant run."""
        if message_id is None:
            return None
        try:
            cls._ensure_table_exists()
            db = cls.get_db_connection()
            if db is None:
                return None
            sql = (
                f"SELECT * FROM {cls.get_table_name_with_db()} "
                "WHERE user_id = %s AND session_uuid = %s AND role = %s AND id < %s "
                "ORDER BY id DESC LIMIT 1"
            )
            rows = db.execute(sql, (user_id, session_uuid, "user", message_id))
            return cls(**rows[0]) if rows else None
        except Exception:
            return None
