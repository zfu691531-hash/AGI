from AGI.models.db.agent import AGIAgentProfile, AGIAgentTestRun, AGIAgentVersion


def test_agent_tables_keep_mutable_drafts_and_immutable_versions_separate():
    assert "UNIQUE KEY `uk_agent_id`" in AGIAgentProfile.create_table_sql
    assert "`draft_json` MEDIUMTEXT NOT NULL" in AGIAgentProfile.create_table_sql
    assert "UNIQUE KEY `uk_agent_version`" in AGIAgentVersion.create_table_sql
    assert "`content_json` MEDIUMTEXT NOT NULL" in AGIAgentVersion.create_table_sql
    assert "`result_json` MEDIUMTEXT NOT NULL" in AGIAgentTestRun.create_table_sql
