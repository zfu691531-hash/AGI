from datetime import datetime
from typing import ClassVar, Optional

from AGI.db.connection import AGIBaseDBModel


class AGICognitiveMemory(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_records"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_records` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `memory_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL, `scope` VARCHAR(24) NOT NULL, `agent_id` VARCHAR(100),
      `level` TINYINT UNSIGNED NOT NULL DEFAULT 1, `memory_type` VARCHAR(30) NOT NULL,
      `title` VARCHAR(255), `content` MEDIUMTEXT NOT NULL, `status` VARCHAR(20) NOT NULL DEFAULT 'active',
      `importance` FLOAT NOT NULL DEFAULT .5, `confidence` FLOAT NOT NULL DEFAULT .5,
      `source_session_id` VARCHAR(64), `source_message_id` VARCHAR(64), `revision` INT UNSIGNED NOT NULL DEFAULT 1,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_memory_id` (`memory_id`),
      KEY `idx_memory_scope` (`user_id`,`scope`,`agent_id`,`status`), KEY `idx_memory_type` (`memory_type`,`level`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; memory_id: str; user_id: str; scope: str; agent_id: Optional[str] = None
    level: int = 1; memory_type: str; title: Optional[str] = None; content: str; status: str = "active"
    importance: float = .5; confidence: float = .5; source_session_id: Optional[str] = None
    source_message_id: Optional[str] = None; revision: int = 1; created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class AGIMemoryRevision(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_revisions"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_revisions` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `revision_id` VARCHAR(64) NOT NULL,
      `memory_id` VARCHAR(64) NOT NULL, `revision_number` INT UNSIGNED NOT NULL,
      `title` VARCHAR(255), `content` MEDIUMTEXT NOT NULL, `change_reason` VARCHAR(100),
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (`id`),
      UNIQUE KEY `uk_revision_id` (`revision_id`), UNIQUE KEY `uk_memory_revision` (`memory_id`,`revision_number`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; revision_id: str; memory_id: str; revision_number: int
    title: Optional[str] = None; content: str; change_reason: Optional[str] = None; created_at: Optional[datetime] = None


class AGIMemoryProposalRow(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_proposals"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_proposals` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `proposal_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL, `agent_id` VARCHAR(100), `proposed_content` MEDIUMTEXT NOT NULL,
      `proposed_title` VARCHAR(255), `proposed_type` VARCHAR(30) NOT NULL, `proposed_level` TINYINT UNSIGNED NOT NULL,
      `source_message_id` VARCHAR(64), `confidence` FLOAT NOT NULL DEFAULT .5, `status` VARCHAR(20) NOT NULL DEFAULT 'pending',
      `confirmed_memory_id` VARCHAR(64), `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `decided_at` DATETIME, PRIMARY KEY (`id`), UNIQUE KEY `uk_proposal_id` (`proposal_id`),
      KEY `idx_proposal_scope` (`user_id`,`agent_id`,`status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; proposal_id: str; user_id: str; agent_id: Optional[str] = None
    proposed_content: str; proposed_title: Optional[str] = None; proposed_type: str = "episodic"
    proposed_level: int = 1; source_message_id: Optional[str] = None; confidence: float = .5
    status: str = "pending"; confirmed_memory_id: Optional[str] = None; created_at: Optional[datetime] = None
    decided_at: Optional[datetime] = None


class AGIMemoryGrantRow(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_grants"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_grants` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `user_id` VARCHAR(64) NOT NULL,
      `agent_id` VARCHAR(100) NOT NULL, `category` VARCHAR(30) NOT NULL, `enabled` TINYINT(1) NOT NULL DEFAULT 1,
      `revision` INT UNSIGNED NOT NULL DEFAULT 1, `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_memory_grant` (`user_id`,`agent_id`,`category`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; user_id: str; agent_id: str; category: str; enabled: int = 1
    revision: int = 1; updated_at: Optional[datetime] = None


class AGIMemoryOutbox(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_outbox"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_outbox` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `event_id` VARCHAR(64) NOT NULL,
      `memory_id` VARCHAR(64) NOT NULL, `event_type` VARCHAR(20) NOT NULL, `payload_json` MEDIUMTEXT NOT NULL,
      `milvus_status` VARCHAR(20) NOT NULL DEFAULT 'pending', `neo4j_status` VARCHAR(20) NOT NULL DEFAULT 'pending',
      `attempts` INT UNSIGNED NOT NULL DEFAULT 0, `last_error` TEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, `processed_at` DATETIME,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_memory_event` (`event_id`), KEY `idx_outbox_status` (`milvus_status`,`neo4j_status`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; event_id: str; memory_id: str; event_type: str; payload_json: str
    milvus_status: str = "pending"; neo4j_status: str = "pending"; attempts: int = 0
    last_error: Optional[str] = None; created_at: Optional[datetime] = None; processed_at: Optional[datetime] = None


class AGIMemorySessionScope(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_session_scopes"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_session_scopes` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `session_uuid` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL, `agent_id` VARCHAR(100), `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_memory_session_scope` (`session_uuid`), KEY `idx_scope_user` (`user_id`,`agent_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; session_uuid: str; user_id: str; agent_id: Optional[str] = None
    created_at: Optional[datetime] = None


class AGIMemoryDreamRun(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_consolidation_runs"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_consolidation_runs` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `run_id` VARCHAR(64) NOT NULL, `user_id` VARCHAR(64) NOT NULL,
      `agent_id` VARCHAR(100), `status` VARCHAR(20) NOT NULL, `summary_json` MEDIUMTEXT,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (`id`), UNIQUE KEY `uk_dream_run` (`run_id`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; run_id: str; user_id: str; agent_id: Optional[str] = None
    status: str; summary_json: Optional[str] = None; created_at: Optional[datetime] = None


class AGIMemoryForgetReceipt(AGIBaseDBModel):
    """Content-free audit proof for an irreversible memory erasure."""

    table_alias: ClassVar[str] = "agi_memory_forget_receipts"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_forget_receipts` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `receipt_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL, `memory_id_hash` CHAR(64) NOT NULL,
      `scope` VARCHAR(24) NOT NULL, `agent_id` VARCHAR(100),
      `cleanup_json` TEXT NOT NULL, `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_forget_receipt` (`receipt_id`),
      KEY `idx_forget_receipt_user` (`user_id`,`created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; receipt_id: str; user_id: str; memory_id_hash: str
    scope: str; agent_id: Optional[str] = None; cleanup_json: str = "{}"
    created_at: Optional[datetime] = None


class AGIMemoryNeuralState(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_neural_states"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_neural_states` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `memory_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL, `agent_id` VARCHAR(100),
      `novelty` FLOAT NOT NULL DEFAULT .5, `goal_relevance` FLOAT NOT NULL DEFAULT .5,
      `emotional_salience` FLOAT NOT NULL DEFAULT 0, `reward_signal` FLOAT NOT NULL DEFAULT 0,
      `prediction_error` FLOAT NOT NULL DEFAULT 0, `activation_count` INT UNSIGNED NOT NULL DEFAULT 0,
      `regions_json` TEXT NOT NULL, `consolidation_state` VARCHAR(24) NOT NULL DEFAULT 'hippocampal',
      `last_activated_at` DATETIME, `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_neural_memory` (`memory_id`),
      KEY `idx_neural_scope` (`user_id`,`agent_id`,`consolidation_state`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; memory_id: str; user_id: str; agent_id: Optional[str] = None
    novelty: float = .5; goal_relevance: float = .5; emotional_salience: float = 0
    reward_signal: float = 0; prediction_error: float = 0; activation_count: int = 0
    regions_json: str = "{}"; consolidation_state: str = "hippocampal"
    last_activated_at: Optional[datetime] = None; created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class AGIMemorySynapse(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_synapses"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_synapses` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `synapse_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL, `agent_id` VARCHAR(100),
      `source_memory_id` VARCHAR(64) NOT NULL, `target_memory_id` VARCHAR(64) NOT NULL,
      `relation_type` VARCHAR(32) NOT NULL, `polarity` TINYINT NOT NULL DEFAULT 1,
      `weight` FLOAT NOT NULL DEFAULT .5, `coactivation_count` INT UNSIGNED NOT NULL DEFAULT 1,
      `plasticity_state` VARCHAR(24) NOT NULL DEFAULT 'labile',
      `last_reinforced_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_synapse_id` (`synapse_id`),
      UNIQUE KEY `uk_synapse_pair` (`source_memory_id`,`target_memory_id`,`relation_type`),
      KEY `idx_synapse_scope` (`user_id`,`agent_id`,`weight`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; synapse_id: str; user_id: str; agent_id: Optional[str] = None
    source_memory_id: str; target_memory_id: str; relation_type: str = "coactivated"
    polarity: int = 1; weight: float = .5; coactivation_count: int = 1
    plasticity_state: str = "labile"; last_reinforced_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class AGIMemoryNeuralEvent(AGIBaseDBModel):
    table_alias: ClassVar[str] = "agi_memory_neural_events"
    create_table_sql: ClassVar[str] = """
    CREATE TABLE IF NOT EXISTS `agi_memory_neural_events` (
      `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT, `event_id` VARCHAR(64) NOT NULL,
      `user_id` VARCHAR(64) NOT NULL, `agent_id` VARCHAR(100), `session_uuid` VARCHAR(64),
      `phase` VARCHAR(32) NOT NULL, `regions_json` TEXT NOT NULL, `memory_ids_json` TEXT NOT NULL,
      `signals_json` TEXT NOT NULL, `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (`id`), UNIQUE KEY `uk_neural_event` (`event_id`),
      KEY `idx_neural_event_scope` (`user_id`,`agent_id`,`created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    id: Optional[int] = None; event_id: str; user_id: str; agent_id: Optional[str] = None
    session_uuid: Optional[str] = None; phase: str; regions_json: str = "{}"
    memory_ids_json: str = "[]"; signals_json: str = "{}"; created_at: Optional[datetime] = None
