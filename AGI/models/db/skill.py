import json
import uuid
from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGISkillRun(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_skill_runs"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_skill_runs` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `run_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL,
      `session_uuid` VARCHAR(64),
      `message_uuid` VARCHAR(64),
      `skill_name` VARCHAR(80) NOT NULL,
      `trigger_source` VARCHAR(30) DEFAULT 'rule',
      `risk_level` VARCHAR(20) DEFAULT 'low',
      `input_json` MEDIUMTEXT,
      `output_json` MEDIUMTEXT,
      `sources_json` MEDIUMTEXT,
      `status` VARCHAR(20) DEFAULT 'success',
      `duration_ms` INT UNSIGNED DEFAULT 0,
      `error_msg` MEDIUMTEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_run_uuid` (`run_uuid`),
      KEY `idx_user_created` (`user_id`, `created_at`),
      KEY `idx_session_created` (`session_uuid`, `created_at`),
      KEY `idx_message_uuid` (`message_uuid`),
      KEY `idx_skill_status` (`skill_name`, `status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='AGI skill execution trace';
    """

    id: Optional[int] = Field(None, description="Primary key")
    run_uuid: Optional[str] = Field(None, description="Run UUID")
    user_id: str = Field(..., description="User ID")
    session_uuid: Optional[str] = Field(None, description="Session UUID")
    message_uuid: Optional[str] = Field(None, description="Message UUID")
    skill_name: str = Field(..., description="Skill name")
    trigger_source: str = Field("rule", description="rule|planner|manual")
    risk_level: str = Field("low", description="low|medium|high")
    input_json: Optional[str] = Field(None, description="Input JSON")
    output_json: Optional[str] = Field(None, description="Output JSON")
    sources_json: Optional[str] = Field(None, description="Sources JSON")
    status: str = Field("success", description="success|failed|skipped")
    duration_ms: int = Field(0, description="Duration ms")
    error_msg: Optional[str] = Field(None, description="Error message")
    created_at: Optional[datetime] = Field(None, description="Created time")

    def save(self) -> int:
        if not self.run_uuid:
            self.run_uuid = uuid.uuid4().hex
        return super().save()

    @staticmethod
    def _loads(value, default):
        if not value:
            return default
        try:
            return json.loads(value)
        except Exception:
            return default

    def to_public_dict(self) -> dict:
        data = self.to_dict()
        data["input"] = self._loads(self.input_json, {})
        data["output"] = self._loads(self.output_json, {})
        data["sources"] = self._loads(self.sources_json, [])
        data.pop("input_json", None)
        data.pop("output_json", None)
        data.pop("sources_json", None)
        return data

    @classmethod
    def list_by_session(cls, user_id: str, session_uuid: str, limit: int = 100, offset: int = 0):
        return cls.find_by(
            user_id=user_id,
            session_uuid=session_uuid,
            limit=limit,
            offset=offset,
            order_by="created_at",
            order="DESC",
        )
