from pathlib import Path

import pytest
from pydantic import ValidationError

from Sophie.knowledge.processor import StructureAwareChunker
from Sophie.knowledge.retrieval import AgentKnowledgeRuntime
from Sophie.knowledge.schemas import KnowledgeBaseCreate, KnowledgeCitation, RetrievalResult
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
