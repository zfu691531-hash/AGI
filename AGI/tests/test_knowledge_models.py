from AGI.models.db.knowledge import (
    AGIAgentKnowledgeBinding,
    AGIKnowledgeBase,
    AGIKnowledgeChunk,
    AGIKnowledgeDocument,
    AGIKnowledgeDocumentRevision,
    AGIKnowledgeIndexVersion,
    AGIKnowledgeIngestionJob,
)
from AGI.models.vdb.knowledge_vector import AGIKnowledgeVector


def test_knowledge_document_can_explicitly_clear_nullable_ingestion_error(monkeypatch):
    observed = {}

    class DB:
        def execute(self, sql, params, commit=False):
            observed.update(sql=sql, params=params, commit=commit)
            return 1

    row = AGIKnowledgeDocument(
        id=7, knowledge_base_id="kb", user_id="user", filename="paper.pdf",
        mime_type="application/pdf", size_bytes=1, checksum="sum", storage_ref="local:x",
        error_code="failed", error_message="failed before",
    )
    monkeypatch.setattr(AGIKnowledgeDocument, "get_db_connection", classmethod(lambda cls: DB()))
    monkeypatch.setattr(AGIKnowledgeDocument, "get_table_name_with_db", classmethod(lambda cls: "agi_memory.agi_knowledge_documents"))
    assert row.clear_ingestion_error() is True
    assert observed == {
        "sql": "UPDATE agi_memory.agi_knowledge_documents SET error_code=NULL, error_message=NULL WHERE id=%s",
        "params": (7,), "commit": True,
    }
    assert row.error_code is None
    assert row.error_message is None


def test_knowledge_tables_keep_bases_documents_chunks_jobs_and_bindings_separate():
    assert "uk_knowledge_base_id" in AGIKnowledgeBase.create_table_sql
    assert "uk_knowledge_document_checksum" in AGIKnowledgeDocument.create_table_sql
    assert "document_revision" in AGIKnowledgeChunk.create_table_sql
    assert "uk_knowledge_revision_number" in AGIKnowledgeDocumentRevision.create_table_sql
    assert "embedding_profile" in AGIKnowledgeIndexVersion.create_table_sql
    assert "target_index_version" in AGIKnowledgeIngestionJob.create_table_sql
    assert "uk_agent_knowledge_pair" in AGIAgentKnowledgeBinding.create_table_sql


def test_knowledge_vector_uses_a_collection_distinct_from_memory():
    assert AGIKnowledgeVector.collection_alias == "agi_knowledge_vectors"
    assert AGIKnowledgeVector.collection_alias != "agi_memory_vectors"
    assert AGIKnowledgeVector.model_fields["embedding"].json_schema_extra["dim"] == 1024
