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
