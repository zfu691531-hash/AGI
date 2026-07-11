import uuid
from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGIDocument(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_documents"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_documents` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `document_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64),
      `filename` VARCHAR(255) NOT NULL,
      `file_type` VARCHAR(30) NOT NULL,
      `title` VARCHAR(255),
      `status` VARCHAR(20) DEFAULT 'ready',
      `char_count` INT UNSIGNED DEFAULT 0,
      `chunk_count` INT UNSIGNED DEFAULT 0,
      `metadata_json` MEDIUMTEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_document_uuid` (`document_uuid`),
      KEY `idx_user_created` (`user_id`, `created_at`),
      KEY `idx_session_created` (`session_uuid`, `created_at`),
      KEY `idx_status` (`status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI uploaded documents';
    """

    id: Optional[int] = Field(None, description="Primary key")
    document_uuid: Optional[str] = Field(None, description="Document UUID")
    user_id: str = Field(..., description="User ID")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    filename: str = Field(..., description="Original filename")
    file_type: str = Field(..., description="File type")
    title: Optional[str] = Field(None, description="Title")
    status: str = Field("ready", description="ready|failed")
    char_count: int = Field(0, description="Character count")
    chunk_count: int = Field(0, description="Chunk count")
    metadata_json: Optional[str] = Field(None, description="Metadata JSON")
    created_at: Optional[datetime] = Field(None, description="Created time")

    def save(self) -> int:
        if not self.document_uuid:
            self.document_uuid = uuid.uuid4().hex
        return super().save()

    @classmethod
    def list_by_user(cls, user_id: str, limit: int = 50, offset: int = 0):
        return cls.find_by(user_id=user_id, limit=limit, offset=offset, order_by="created_at", order="DESC")


class AGIDocumentChunk(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_document_chunks"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_document_chunks` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `chunk_uuid` VARCHAR(64) NOT NULL,
      `document_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64),
      `filename` VARCHAR(255),
      `chunk_index` INT UNSIGNED NOT NULL,
      `content` MEDIUMTEXT NOT NULL,
      `token_estimate` INT UNSIGNED DEFAULT 0,
      `metadata_json` MEDIUMTEXT,
      `vector_status` VARCHAR(20) DEFAULT 'pending',
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_chunk_uuid` (`chunk_uuid`),
      KEY `idx_document_index` (`document_uuid`, `chunk_index`),
      KEY `idx_user_created` (`user_id`, `created_at`),
      KEY `idx_session_created` (`session_uuid`, `created_at`),
      KEY `idx_vector_status` (`vector_status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI document chunks';
    """

    id: Optional[int] = Field(None, description="Primary key")
    chunk_uuid: Optional[str] = Field(None, description="Chunk UUID")
    document_uuid: str = Field(..., description="Document UUID")
    user_id: str = Field(..., description="User ID")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    filename: Optional[str] = Field(None, description="Filename")
    chunk_index: int = Field(..., description="Chunk index")
    content: str = Field(..., description="Chunk content")
    token_estimate: int = Field(0, description="Token estimate")
    metadata_json: Optional[str] = Field(None, description="Metadata JSON")
    vector_status: str = Field("pending", description="Vector status")
    created_at: Optional[datetime] = Field(None, description="Created time")

    def save(self) -> int:
        if not self.chunk_uuid:
            self.chunk_uuid = uuid.uuid4().hex
        return super().save()

    @classmethod
    def list_by_document(cls, user_id: str, document_uuid: str, limit: int = 200):
        return cls.find_by(
            user_id=user_id,
            document_uuid=document_uuid,
            limit=limit,
            order_by="chunk_index",
            order="ASC",
        )
