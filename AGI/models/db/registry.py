from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGIRegistryComponent(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_registry_components"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_registry_components` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `component_id` VARCHAR(100) NOT NULL,
      `component_type` VARCHAR(30) NOT NULL,
      `origin` VARCHAR(20) NOT NULL,
      `name` VARCHAR(200) NOT NULL,
      `status` VARCHAR(20) NOT NULL DEFAULT 'draft',
      `draft_json` MEDIUMTEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_component_id` (`component_id`),
      KEY `idx_type_status` (`component_type`, `status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    component_id: str
    component_type: str
    origin: str
    name: str
    status: str = "draft"
    draft_json: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class AGIRegistryVersion(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_registry_versions"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_registry_versions` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `version_id` VARCHAR(64) NOT NULL,
      `component_id` VARCHAR(100) NOT NULL,
      `version_number` INT UNSIGNED NOT NULL,
      `content_json` MEDIUMTEXT NOT NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_version_id` (`version_id`),
      UNIQUE KEY `uk_component_version` (`component_id`, `version_number`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    version_id: str
    component_id: str
    version_number: int
    content_json: str
    created_at: Optional[datetime] = None


class AGIRegistrySnapshot(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_registry_snapshots"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_registry_snapshots` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `snapshot_id` VARCHAR(64) NOT NULL,
      `versions_json` MEDIUMTEXT NOT NULL,
      `is_current` TINYINT(1) NOT NULL DEFAULT 0,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_snapshot_id` (`snapshot_id`),
      KEY `idx_current` (`is_current`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    snapshot_id: str
    versions_json: str
    is_current: int = 0
    created_at: Optional[datetime] = None


class AGIRegistryTestRun(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_registry_test_runs"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_registry_test_runs` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `test_id` VARCHAR(64) NOT NULL,
      `component_id` VARCHAR(100) NOT NULL,
      `result_json` MEDIUMTEXT NOT NULL,
      `status` VARCHAR(20) NOT NULL,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_test_id` (`test_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None
    test_id: str
    component_id: str
    result_json: str
    status: str
    created_at: Optional[datetime] = None

