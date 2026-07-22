from AGI.models.vdb.knowledge_vector import AGIKnowledgeVector


def test_batch_insert_preserves_required_empty_string_fields(monkeypatch):
    observed = {}

    class Connection:
        def insert(self, collection_name, data):
            observed["collection_name"] = collection_name
            observed["data"] = data
            return {"success": True, "insert_count": len(data)}

    monkeypatch.setattr(AGIKnowledgeVector, "get_connection", classmethod(lambda cls: Connection()))
    monkeypatch.setattr(AGIKnowledgeVector, "_collection_checked", True)
    row = AGIKnowledgeVector(
        chunk_id="chunk", document_id="doc", knowledge_base_id="kb", user_id="user",
        index_version=1, filename="paper.pdf", page_number=1, section_path="",
        content="content", embedding=[0.0] * 1024,
    )
    result = AGIKnowledgeVector.batch_insert([row])
    assert result["insert_count"] == 1
    assert observed["collection_name"] == "agi_knowledge_vectors"
    assert "section_path" in observed["data"][0]
    assert observed["data"][0]["section_path"] == ""
