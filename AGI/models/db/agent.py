from datetime import datetime
from typing import ClassVar, Optional

from AGI.db.connection import AGIBaseDBModel


class AGIAgentProfile(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_agent_profiles"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_agent_profiles` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `agent_id` VARCHAR(100) NOT NULL,
      `status` VARCHAR(20) NOT NULL DEFAULT 'draft',
      `draft_json` MEDIUMTEXT NOT NULL,
      `current_version_id` VARCHAR(64),
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_agent_id` (`agent_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    agent_id: str
    status: str = "draft"
    draft_json: str
    current_version_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class AGIAgentVersion(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_agent_versions"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_agent_versions` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `version_id` VARCHAR(64) NOT NULL,
      `agent_id` VARCHAR(100) NOT NULL,
      `version_number` INT UNSIGNED NOT NULL,
      `content_json` MEDIUMTEXT NOT NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_agent_version` (`version_id`),
      UNIQUE KEY `uk_agent_version_number` (`agent_id`, `version_number`),
      KEY `idx_agent_id` (`agent_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    version_id: str
    agent_id: str
    version_number: int
    content_json: str
    created_at: Optional[datetime] = None


class AGIAgentTestRun(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_agent_test_runs"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_agent_test_runs` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `test_id` VARCHAR(64) NOT NULL,
      `agent_id` VARCHAR(100) NOT NULL,
      `result_json` MEDIUMTEXT NOT NULL,
      `status` VARCHAR(20) NOT NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_agent_test` (`test_id`),
      KEY `idx_agent_id` (`agent_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    test_id: str
    agent_id: str
    result_json: str
    status: str
    created_at: Optional[datetime] = None
