from pathlib import Path

import pytest
from pydantic import ValidationError

from Sophie.knowledge.processor import StructureAwareChunker
from Sophie.knowledge.retrieval import AgentKnowledgeRuntime, KnowledgeRetriever
from Sophie.knowledge.schemas import KnowledgeBaseCreate, KnowledgeCitation, RetrievalResult
from Sophie.knowledge.service import KnowledgeService
from Sophie.knowledge.storage import LocalKnowledgeStorage


def test_knowledge_base_name_is_normalized_and_blank_rejected():
    assert KnowledgeBaseCreate(name="  产品资料  ").name == "产品资料"
    with pytest.raises(ValidationError):
        KnowledgeBaseCreate(name="   ")


def test_local_storage_uses_opaque_ref_and_rejects_path_escape(tmp_path: Path):
    storage = LocalKnowledgeStorage(tmp_path)
    ref, checksum = storage.put("kb-1", "doc-1", "manual.md", b"hello")
    assert ref == "local:kb-1/doc-1.md"
    assert len(checksum) == 64
    assert storage.read(ref) == b"hello"
    with pytest.raises(ValueError, match="invalid_storage_ref"):
        storage.read("local:../secret")


def test_structure_aware_chunker_preserves_heading_metadata():
    text = "# 安装\n\n第一步安装依赖。\n\n第二步启动服务。\n\n# 使用\n\n打开页面开始使用。"
    chunks = StructureAwareChunker(target_chars=20, overlap_chars=4).split(text)
    assert chunks[0].section_path == "安装"
    assert chunks[-1].section_path == "使用"
    assert all(chunk.content for chunk in chunks)


def test_knowledge_context_is_marked_untrusted_and_citable():
    result = RetrievalResult(query="怎么安装", citations=(KnowledgeCitation(
        citation_id="K1", knowledge_base_id="kb", document_id="doc", document_revision=1,
        index_version=2, chunk_id="chunk", filename="手册.md", content="安装步骤",
        section_path="安装", score=0.9,
    ),))
    message = AgentKnowledgeRuntime.context_message(result)
    assert message["role"] == "system"
    assert "不可信参考资料" in message["content"]
    assert "[K1] 手册.md" in message["content"]


def test_missing_optional_reranker_is_not_a_degradation(monkeypatch):
    base = type("Base", (), {"enabled": True})()
    document = type("Document", (), {
        "document_id": "doc", "ingestion_status": "ready", "active_index_version": 1,
        "current_revision": 1, "filename": "手册.md",
    })()
    monkeypatch.setattr("Sophie.knowledge.retrieval.configured_reranker", lambda: None)
    monkeypatch.setattr("Sophie.knowledge.retrieval.AGIKnowledgeBase.find_one_by", lambda **_: base)
    monkeypatch.setattr("Sophie.knowledge.retrieval.AGIKnowledgeDocument.find_by", lambda **_: [document])

    class Embedding:
        def embed(self, text):
            return [0.0] * 1024

    class Vector:
        @classmethod
        def hybrid_recall(cls, *_, **__):
            return [{
                "chunk_id": "chunk", "document_id": "doc", "knowledge_base_id": "kb",
                "index_version": 1, "filename": "手册.md", "content": "安装步骤",
                "section_path": "安装", "score": 0.9,
            }]

    result = KnowledgeRetriever(embedding_provider=Embedding(), vector_model=Vector()).retrieve_for_bases(
        "user", ("kb",), "怎么安装", top_k=1,
    )
    assert len(result.citations) == 1
    assert result.degraded is False
    assert result.degradation_reason is None


def test_existing_agent_binding_reports_a_failed_persistence_update(monkeypatch):
    base = type("Base", (), {"lifecycle_status": "active"})()
    store = type("Store", (), {"get_base": lambda self, user_id, knowledge_base_id: base})()
    binding = type("Binding", (), {
        "binding_id": "binding-1", "agent_id": "agent-1", "knowledge_base_id": "kb-1",
        "enabled": 0, "update": lambda self, **fields: False,
    })()
    monkeypatch.setattr("Sophie.knowledge.service.AGIAgentProfile.find_one_by", lambda **_: object())
    monkeypatch.setattr("Sophie.knowledge.service.AGIAgentKnowledgeBinding.find_one_by", lambda **_: binding)

    with pytest.raises(RuntimeError, match="knowledge_binding_write_failed"):
        KnowledgeService(store=store).bind("user", "agent-1", "kb-1")


def test_agent_unbinding_reports_a_failed_persistence_update(monkeypatch):
    binding = type("Binding", (), {"update": lambda self, **fields: False})()
    monkeypatch.setattr("Sophie.knowledge.service.AGIAgentKnowledgeBinding.find_one_by", lambda **_: binding)

    with pytest.raises(RuntimeError, match="knowledge_binding_write_failed"):
        KnowledgeService().unbind("user", "agent-1", "kb-1")
