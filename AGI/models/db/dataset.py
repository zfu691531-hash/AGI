import json
import uuid
from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGIDataset(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_datasets"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_datasets` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `dataset_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `name` VARCHAR(255) NOT NULL,
      `description` TEXT,
      `purpose` VARCHAR(30) NOT NULL DEFAULT 'both',
      `source_type` VARCHAR(30) NOT NULL DEFAULT 'manual',
      `source_uri` TEXT,
      `data_format` VARCHAR(20) NOT NULL DEFAULT 'jsonl',
      `status` VARCHAR(20) NOT NULL DEFAULT 'ready',
      `sample_count` INT UNSIGNED NOT NULL DEFAULT 0,
      `valid_count` INT UNSIGNED NOT NULL DEFAULT 0,
      `warning_count` INT UNSIGNED NOT NULL DEFAULT 0,
      `token_estimate` INT UNSIGNED NOT NULL DEFAULT 0,
      `content_sha256` VARCHAR(64),
      `schema_definition_json` MEDIUMTEXT,
      `tags_json` TEXT,
      `source_audit_json` MEDIUMTEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_dataset_uuid` (`dataset_uuid`),
      KEY `idx_dataset_user_updated` (`user_id`, `updated_at`),
      KEY `idx_dataset_user_purpose` (`user_id`, `purpose`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Sophie training and evaluation datasets';
    """

    id: Optional[int] = Field(None)
    dataset_uuid: Optional[str] = Field(None)
    user_id: str
    name: str
    description: Optional[str] = None
    purpose: str = "both"
    source_type: str = "manual"
    source_uri: Optional[str] = None
    data_format: str = "jsonl"
    status: str = "ready"
    sample_count: int = 0
    valid_count: int = 0
    warning_count: int = 0
    token_estimate: int = 0
    content_sha256: Optional[str] = None
    schema_definition_json: Optional[str] = None
    tags_json: Optional[str] = None
    source_audit_json: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def save(self) -> int:
        if not self.dataset_uuid:
            self.dataset_uuid = uuid.uuid4().hex
        return super().save()

    @classmethod
    def list_by_user(cls, user_id: str, limit: int = 100, offset: int = 0):
        return cls.find_by(user_id=user_id, limit=limit, offset=offset, order_by="updated_at", order="DESC")

    def to_public_dict(self) -> dict:
        def decode(value: Optional[str], fallback):
            try:
                parsed = json.loads(value or "")
                return parsed if isinstance(parsed, type(fallback)) else fallback
            except (TypeError, ValueError):
                return fallback

        return {
            "dataset_uuid": self.dataset_uuid,
            "name": self.name,
            "description": self.description or "",
            "purpose": self.purpose,
            "source_type": self.source_type,
            "source_uri": self.source_uri,
            "data_format": self.data_format,
            "status": self.status,
            "sample_count": self.sample_count,
            "valid_count": self.valid_count,
            "warning_count": self.warning_count,
            "token_estimate": self.token_estimate,
            "content_sha256": self.content_sha256,
            "schema": decode(self.schema_definition_json, {}),
            "tags": decode(self.tags_json, []),
            "source_audit": decode(self.source_audit_json, {}),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def ensure_schema_compatibility(cls) -> bool:
        """Upgrade dataset tables created by the earlier schema_json prototype."""
        db = cls.get_db_connection()
        columns = db.execute("SHOW COLUMNS FROM agi_datasets")
        names = {row.get("Field") for row in columns}
        if "schema_definition_json" not in names:
            changed = db.execute(
                "ALTER TABLE agi_datasets "
                "ADD COLUMN schema_definition_json MEDIUMTEXT AFTER content_sha256"
            )
            if changed == -1:
                return False
        if "schema_json" in names:
            copied = db.execute(
                "UPDATE agi_datasets "
                "SET schema_definition_json = COALESCE(schema_definition_json, schema_json)"
            )
            if copied == -1:
                return False
        return True


class AGIDatasetSample(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_dataset_samples"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_dataset_samples` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `sample_uuid` VARCHAR(64) NOT NULL,
      `dataset_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `sample_index` INT UNSIGNED NOT NULL,
      `content_json` MEDIUMTEXT NOT NULL,
      `validation_status` VARCHAR(20) NOT NULL DEFAULT 'valid',
      `validation_issue` VARCHAR(500),
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_dataset_sample_uuid` (`sample_uuid`),
      UNIQUE KEY `uk_dataset_sample_index` (`dataset_uuid`, `sample_index`),
      KEY `idx_dataset_samples` (`user_id`, `dataset_uuid`, `sample_index`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Rows belonging to Sophie datasets';
    """

    id: Optional[int] = Field(None)
    sample_uuid: Optional[str] = Field(None)
    dataset_uuid: str
    user_id: str
    sample_index: int
    content_json: str
    validation_status: str = "valid"
    validation_issue: Optional[str] = None
    created_at: Optional[datetime] = None

    def save(self) -> int:
        if not self.sample_uuid:
            self.sample_uuid = uuid.uuid4().hex
        return super().save()

    @classmethod
    def list_by_dataset(cls, user_id: str, dataset_uuid: str, limit: int = 100, offset: int = 0):
        return cls.find_by(
            user_id=user_id,
            dataset_uuid=dataset_uuid,
            limit=limit,
            offset=offset,
            order_by="sample_index",
            order="ASC",
        )

    def to_public_dict(self) -> dict:
        try:
            content = json.loads(self.content_json)
        except (TypeError, ValueError):
            content = {"raw": self.content_json}
        return {
            "sample_uuid": self.sample_uuid,
            "sample_index": self.sample_index,
            "content": content,
            "validation_status": self.validation_status,
            "validation_issue": self.validation_issue,
        }


class AGIDatasetJob(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_dataset_jobs"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_dataset_jobs` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `job_uuid` VARCHAR(64) NOT NULL,
      `dataset_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `kind` VARCHAR(30) NOT NULL,
      `status` VARCHAR(30) NOT NULL DEFAULT 'waiting_for_executor',
      `target_id` VARCHAR(255),
      `config_json` MEDIUMTEXT,
      `run_message_uuid` VARCHAR(64),
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_dataset_job_uuid` (`job_uuid`),
      KEY `idx_dataset_jobs` (`user_id`, `dataset_uuid`, `created_at`),
      KEY `idx_dataset_job_run` (`user_id`, `run_message_uuid`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Prepared fine-tuning and agent evaluation jobs';
    """

    id: Optional[int] = Field(None)
    job_uuid: Optional[str] = Field(None)
    dataset_uuid: str
    user_id: str
    kind: str
    status: str = "waiting_for_executor"
    target_id: Optional[str] = None
    config_json: Optional[str] = None
    run_message_uuid: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def save(self) -> int:
        if not self.job_uuid:
            self.job_uuid = uuid.uuid4().hex
        return super().save()

    @classmethod
    def list_by_dataset(cls, user_id: str, dataset_uuid: str, limit: int = 50):
        return cls.find_by(
            user_id=user_id,
            dataset_uuid=dataset_uuid,
            limit=limit,
            order_by="created_at",
            order="DESC",
        )

    def to_public_dict(self) -> dict:
        try:
            config = json.loads(self.config_json or "{}")
        except (TypeError, ValueError):
            config = {}
        return {
            "job_uuid": self.job_uuid,
            "dataset_uuid": self.dataset_uuid,
            "kind": self.kind,
            "status": self.status,
            "target_id": self.target_id,
            "config": config,
            "run_message_uuid": self.run_message_uuid,
            "next_step": (
                "配置模型训练执行器后提交此任务。"
                if self.kind == "fine_tuning"
                else "配置 Agent 评测执行器后提交此任务；执行结果将关联到运行记录。"
            ),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
