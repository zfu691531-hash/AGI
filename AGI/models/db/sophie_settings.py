from datetime import datetime
from typing import ClassVar, Optional

from pydantic import Field

from AGI.db.connection import AGIBaseDBModel


class AGISophieSettings(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_sophie_settings"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_sophie_settings` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      `user_id` VARCHAR(64) NOT NULL,
      `settings_json` MEDIUMTEXT NOT NULL,
      `version` INT UNSIGNED NOT NULL DEFAULT 1,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`),
      UNIQUE KEY `uk_sophie_settings_user` (`user_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """

    id: Optional[int] = None
    user_id: str
    settings_json: str
    version: int = 1
    created_at: Optional[datetime] = Field(None)
    updated_at: Optional[datetime] = Field(None)
