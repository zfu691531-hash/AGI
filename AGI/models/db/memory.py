import uuid
from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGIMemoryItem(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_items"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_items` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `memory_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64),
      `memory_type` VARCHAR(30) NOT NULL COMMENT 'profile|conversation|drawing|correction|preference',
      `title` VARCHAR(255),
      `content` MEDIUMTEXT NOT NULL,
      `source_id` VARCHAR(64),
      `source_type` VARCHAR(30),
      `metadata_json` MEDIUMTEXT,
      `vector_status` VARCHAR(20) DEFAULT 'pending' COMMENT 'pending|synced|failed|skipped',
      `importance` FLOAT DEFAULT 0.5,
      `superseded_by` VARCHAR(64),
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      `embedded_at` DATETIME,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_memory_uuid` (`memory_uuid`),
      KEY `idx_user_type` (`user_id`, `memory_type`),
      KEY `idx_session` (`session_uuid`),
      KEY `idx_vector_status` (`vector_status`),
      KEY `idx_created_at` (`created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI long-term memory items';
    """

    id: Optional[int] = Field(None, description="Primary key")
    memory_uuid: Optional[str] = Field(None, description="Memory UUID")
    user_id: str = Field(..., description="User ID")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    memory_type: str = Field(..., description="Memory type")
    title: Optional[str] = Field(None, description="Title")
    content: str = Field(..., description="Memory content")
    source_id: Optional[str] = Field(None, description="Source id")
    source_type: Optional[str] = Field(None, description="Source type")
    metadata_json: Optional[str] = Field(None, description="Metadata JSON")
    vector_status: str = Field("pending", description="Vector sync status")
    importance: float = Field(0.5, description="Importance")
    superseded_by: Optional[str] = Field(None, description="Newer memory UUID")
    created_at: Optional[datetime] = Field(None, description="Created time")
    updated_at: Optional[datetime] = Field(None, description="Updated time")
    embedded_at: Optional[datetime] = Field(None, description="Embedded time")

    def save(self) -> int:
        if not self.memory_uuid:
            self.memory_uuid = uuid.uuid4().hex
        return super().save()

    @classmethod
    def pending_vector_items(cls, limit: int = 100, user_id: str = None):
        filters = {"vector_status": "pending"}
        if user_id:
            filters["user_id"] = user_id
        return cls.find_by(limit=limit, order_by="created_at", order="ASC", **filters)
