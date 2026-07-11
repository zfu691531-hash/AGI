import uuid
from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGIDrawingTask(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_drawing_tasks"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_drawing_tasks` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `task_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64),
      `prompt` MEDIUMTEXT NOT NULL,
      `revised_prompt` MEDIUMTEXT,
      `provider` VARCHAR(50) DEFAULT 'dashscope',
      `model_name` VARCHAR(100),
      `status` VARCHAR(20) DEFAULT 'pending' COMMENT 'pending|running|success|failed',
      `error_msg` MEDIUMTEXT,
      `metadata_json` MEDIUMTEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      `completed_at` DATETIME,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_task_uuid` (`task_uuid`),
      KEY `idx_user_created` (`user_id`, `created_at`),
      KEY `idx_session` (`session_uuid`),
      KEY `idx_status` (`status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI drawing tasks';
    """

    id: Optional[int] = Field(None, description="Primary key")
    task_uuid: Optional[str] = Field(None, description="Task UUID")
    user_id: str = Field(..., description="User ID")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    prompt: str = Field(..., description="Prompt")
    revised_prompt: Optional[str] = Field(None, description="Revised prompt")
    provider: str = Field("dashscope", description="Provider")
    model_name: Optional[str] = Field(None, description="Model")
    status: str = Field("pending", description="Status")
    error_msg: Optional[str] = Field(None, description="Error")
    metadata_json: Optional[str] = Field(None, description="Metadata JSON")
    created_at: Optional[datetime] = Field(None, description="Created time")
    updated_at: Optional[datetime] = Field(None, description="Updated time")
    completed_at: Optional[datetime] = Field(None, description="Completed time")

    def save(self) -> int:
        if not self.task_uuid:
            self.task_uuid = uuid.uuid4().hex
        return super().save()


class AGIDrawingOutput(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_drawing_outputs"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_drawing_outputs` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `output_uuid` VARCHAR(64) NOT NULL,
      `task_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64),
      `bucket_name` VARCHAR(128),
      `object_name` VARCHAR(500),
      `image_url` TEXT,
      `width` INT,
      `height` INT,
      `prompt` MEDIUMTEXT,
      `metadata_json` MEDIUMTEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_output_uuid` (`output_uuid`),
      KEY `idx_task_uuid` (`task_uuid`),
      KEY `idx_user_created` (`user_id`, `created_at`),
      KEY `idx_session` (`session_uuid`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI drawing outputs';
    """

    id: Optional[int] = Field(None, description="Primary key")
    output_uuid: Optional[str] = Field(None, description="Output UUID")
    task_uuid: str = Field(..., description="Task UUID")
    user_id: str = Field(..., description="User ID")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    bucket_name: Optional[str] = Field(None, description="MinIO bucket")
    object_name: Optional[str] = Field(None, description="MinIO object")
    image_url: Optional[str] = Field(None, description="Presigned URL")
    width: Optional[int] = Field(None, description="Width")
    height: Optional[int] = Field(None, description="Height")
    prompt: Optional[str] = Field(None, description="Prompt")
    metadata_json: Optional[str] = Field(None, description="Metadata JSON")
    created_at: Optional[datetime] = Field(None, description="Created time")

    def save(self) -> int:
        if not self.output_uuid:
            self.output_uuid = uuid.uuid4().hex
        return super().save()

