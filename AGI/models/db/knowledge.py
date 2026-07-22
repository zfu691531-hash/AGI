import uuid
from datetime import datetime
from typing import ClassVar, Optional

from AGI.db.connection import AGIBaseDBModel


class AGIKnowledgeBase(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_knowledge_bases"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_knowledge_bases` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `knowledge_base_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `name` VARCHAR(100) NOT NULL,
      `description` VARCHAR(500) NOT NULL DEFAULT '',
      `enabled` TINYINT(1) NOT NULL DEFAULT 1,
      `lifecycle_status` VARCHAR(20) NOT NULL DEFAULT 'active',
      `settings_json` MEDIUMTEXT NOT NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_knowledge_base_id` (`knowledge_base_id`),
      KEY `idx_knowledge_user_updated` (`user_id`, `updated_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    knowledge_base_id: Optional[str] = None
    user_id: str
    name: str
    description: str = ""
    enabled: int = 1
    lifecycle_status: str = "active"
    settings_json: str = "{}"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def save(self) -> int:
        self.knowledge_base_id = self.knowledge_base_id or uuid.uuid4().hex
        return super().save()


class AGIKnowledgeDocument(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_knowledge_documents"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_knowledge_documents` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `document_id` VARCHAR(64) NOT NULL,
      `knowledge_base_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `filename` VARCHAR(255) NOT NULL,
      `mime_type` VARCHAR(100) NOT NULL,
      `size_bytes` BIGINT UNSIGNED NOT NULL,
      `checksum` VARCHAR(64) NOT NULL,
      `storage_ref` VARCHAR(1024) NOT NULL,
      `enabled` TINYINT(1) NOT NULL DEFAULT 1,
      `lifecycle_status` VARCHAR(20) NOT NULL DEFAULT 'active',
      `ingestion_status` VARCHAR(20) NOT NULL DEFAULT 'queued',
      `ingestion_stage` VARCHAR(30) NOT NULL DEFAULT 'uploaded',
      `progress` TINYINT UNSIGNED NOT NULL DEFAULT 0,
      `error_code` VARCHAR(64),
      `error_message` VARCHAR(500),
      `current_revision` INT UNSIGNED NOT NULL DEFAULT 1,
      `active_index_version` INT UNSIGNED,
      `char_count` INT UNSIGNED NOT NULL DEFAULT 0,
      `chunk_count` INT UNSIGNED NOT NULL DEFAULT 0,
      `metadata_json` MEDIUMTEXT NOT NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      `deleted_at` DATETIME,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_knowledge_document_id` (`document_id`),
      UNIQUE KEY `uk_knowledge_document_checksum` (`knowledge_base_id`, `checksum`),
      KEY `idx_knowledge_document_scope` (`user_id`, `knowledge_base_id`, `lifecycle_status`, `enabled`),
      KEY `idx_knowledge_document_ingestion` (`ingestion_status`, `updated_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    document_id: Optional[str] = None
    knowledge_base_id: str
    user_id: str
    filename: str
    mime_type: str
    size_bytes: int
    checksum: str
    storage_ref: str
    enabled: int = 1
    lifecycle_status: str = "active"
    ingestion_status: str = "queued"
    ingestion_stage: str = "uploaded"
    progress: int = 0
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    current_revision: int = 1
    active_index_version: Optional[int] = None
    char_count: int = 0
    chunk_count: int = 0
    metadata_json: str = "{}"
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None

    def save(self) -> int:
        self.document_id = self.document_id or uuid.uuid4().hex
        return super().save()

    def clear_ingestion_error(self) -> bool:
        """Explicitly write SQL NULL; BaseDBModel.update ignores None values."""
        if self.id is None:
            return False
        db = self.get_db_connection()
        if db is None:
            return False
        table = self.get_table_name_with_db()
        affected = db.execute(
            f"UPDATE {table} SET error_code=NULL, error_message=NULL WHERE id=%s",
            (self.id,), commit=True,
        )
        if affected > 0:
            self.error_code = None
            self.error_message = None
            return True
        return False


class AGIKnowledgeChunk(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_knowledge_chunks"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_knowledge_chunks` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `chunk_id` VARCHAR(64) NOT NULL,
      `document_id` VARCHAR(64) NOT NULL,
      `knowledge_base_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `document_revision` INT UNSIGNED NOT NULL,
      `index_version` INT UNSIGNED NOT NULL,
      `chunk_index` INT UNSIGNED NOT NULL,
      `content` MEDIUMTEXT NOT NULL,
      `content_hash` VARCHAR(64) NOT NULL,
      `token_count` INT UNSIGNED NOT NULL DEFAULT 0,
      `page_number` INT UNSIGNED,
      `section_path` VARCHAR(500),
      `metadata_json` MEDIUMTEXT NOT NULL,
      `vector_status` VARCHAR(20) NOT NULL DEFAULT 'pending',
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_knowledge_chunk_id` (`chunk_id`),
      UNIQUE KEY `uk_knowledge_chunk_version` (`document_id`, `index_version`, `chunk_index`),
      KEY `idx_knowledge_chunk_scope` (`user_id`, `knowledge_base_id`, `document_id`, `index_version`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    chunk_id: Optional[str] = None
    document_id: str
    knowledge_base_id: str
    user_id: str
    document_revision: int
    index_version: int
    chunk_index: int
    content: str
    content_hash: str
    token_count: int = 0
    page_number: Optional[int] = None
    section_path: Optional[str] = None
    metadata_json: str = "{}"
    vector_status: str = "pending"
    created_at: Optional[datetime] = None

    def save(self) -> int:
        self.chunk_id = self.chunk_id or uuid.uuid4().hex
        return super().save()


class AGIKnowledgeDocumentRevision(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_knowledge_document_revisions"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_knowledge_document_revisions` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `revision_id` VARCHAR(64) NOT NULL,
      `document_id` VARCHAR(64) NOT NULL,
      `revision_number` INT UNSIGNED NOT NULL,
      `checksum` VARCHAR(64) NOT NULL,
      `storage_ref` VARCHAR(1024) NOT NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_knowledge_revision_id` (`revision_id`),
      UNIQUE KEY `uk_knowledge_revision_number` (`document_id`, `revision_number`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    revision_id: Optional[str] = None
    document_id: str
    revision_number: int
    checksum: str
    storage_ref: str
    created_at: Optional[datetime] = None

    def save(self) -> int:
        self.revision_id = self.revision_id or uuid.uuid4().hex
        return super().save()


class AGIKnowledgeIndexVersion(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_knowledge_index_versions"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_knowledge_index_versions` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `index_version_id` VARCHAR(64) NOT NULL,
      `document_id` VARCHAR(64) NOT NULL,
      `index_version` INT UNSIGNED NOT NULL,
      `status` VARCHAR(20) NOT NULL DEFAULT 'building',
      `parser_profile` VARCHAR(100) NOT NULL,
      `chunker_profile` VARCHAR(100) NOT NULL,
      `embedding_profile` VARCHAR(100) NOT NULL,
      `retrieval_profile` VARCHAR(100) NOT NULL,
      `embedding_dimension` INT UNSIGNED NOT NULL,
      `chunk_count` INT UNSIGNED NOT NULL DEFAULT 0,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `activated_at` DATETIME,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_knowledge_index_version_id` (`index_version_id`),
      UNIQUE KEY `uk_knowledge_index_version` (`document_id`, `index_version`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    index_version_id: Optional[str] = None
    document_id: str
    index_version: int
    status: str = "building"
    parser_profile: str = "general-v1"
    chunker_profile: str = "structure-aware-v1"
    embedding_profile: str = "provider-default-v1"
    retrieval_profile: str = "hybrid-rerank-v1"
    embedding_dimension: int = 1024
    chunk_count: int = 0
    created_at: Optional[datetime] = None
    activated_at: Optional[datetime] = None

    def save(self) -> int:
        self.index_version_id = self.index_version_id or uuid.uuid4().hex
        return super().save()


class AGIKnowledgeIngestionJob(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_knowledge_ingestion_jobs"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_knowledge_ingestion_jobs` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `job_id` VARCHAR(64) NOT NULL,
      `document_id` VARCHAR(64) NOT NULL,
      `target_index_version` INT UNSIGNED NOT NULL,
      `status` VARCHAR(20) NOT NULL DEFAULT 'queued',
      `attempt` INT UNSIGNED NOT NULL DEFAULT 0,
      `max_attempts` INT UNSIGNED NOT NULL DEFAULT 3,
      `lease_until` DATETIME,
      `next_retry_at` DATETIME,
      `error_code` VARCHAR(64),
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `started_at` DATETIME,
      `finished_at` DATETIME,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_knowledge_job_id` (`job_id`),
      UNIQUE KEY `uk_knowledge_job_version` (`document_id`, `target_index_version`),
      KEY `idx_knowledge_job_claim` (`status`, `next_retry_at`, `lease_until`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    job_id: Optional[str] = None
    document_id: str
    target_index_version: int
    status: str = "queued"
    attempt: int = 0
    max_attempts: int = 3
    lease_until: Optional[datetime] = None
    next_retry_at: Optional[datetime] = None
    error_code: Optional[str] = None
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    def save(self) -> int:
        self.job_id = self.job_id or uuid.uuid4().hex
        return super().save()


class AGIAgentKnowledgeBinding(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_agent_knowledge_bindings"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_agent_knowledge_bindings` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `binding_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `agent_id` VARCHAR(100) NOT NULL,
      `knowledge_base_id` VARCHAR(64) NOT NULL,
      `enabled` TINYINT(1) NOT NULL DEFAULT 1,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_agent_knowledge_binding_id` (`binding_id`),
      UNIQUE KEY `uk_agent_knowledge_pair` (`user_id`, `agent_id`, `knowledge_base_id`),
      KEY `idx_agent_knowledge_scope` (`user_id`, `agent_id`, `enabled`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    binding_id: Optional[str] = None
    user_id: str
    agent_id: str
    knowledge_base_id: str
    enabled: int = 1
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def save(self) -> int:
        self.binding_id = self.binding_id or uuid.uuid4().hex
        return super().save()
