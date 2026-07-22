import math

from AGI.memory.indexing import MemoryIndexCoordinator, local_embedding
from AGI.memory.schemas import MemoryRecord
from AGI.memory.service import CognitiveMemoryService
from AGI.models.vdb.cognitive_memory_vector import AGICognitiveMemoryVector


class SynonymEmbedding:
    """Network-free semantic-provider double for write/query contract tests."""

    def __init__(self):
        self.calls = []

    def embed(self, text):
        self.calls.append(text)
        vector = [0.0] * 1024
        if any(term in text for term in ("简短", "简洁", "精炼")):
            vector[7] = 1.0
        else:
            vector[11] = 1.0
        return vector


class UnavailableEmbedding:
    def embed(self, _text):
        raise RuntimeError("offline")


def _preference():
    return MemoryRecord(
        memory_id="preference", user_id="u1", scope="sophie_global",
        level=2, memory_type="preference", title="回答风格",
        content="用户偏好简洁回答",
    )


def test_semantic_embedder_is_shared_by_index_and_query_with_1024_dimensions(monkeypatch):
    provider = SynonymEmbedding()
    indexer = MemoryIndexCoordinator(embedding_provider=provider)
    service = CognitiveMemoryService(indexer=indexer)
    captured = {}

    monkeypatch.setattr(service, "list", lambda *_args, **_kwargs: [_preference()])
    monkeypatch.setattr(service.neural, "activate", lambda *_args, **_kwargs: {})

    def search(query, embedding, *_args):
        captured.update(query=query, embedding=embedding)
        return [{"memory_id": "preference"}]

    monkeypatch.setattr(AGICognitiveMemoryVector, "scoped_search", search)
    monkeypatch.setattr(AGICognitiveMemoryVector, "delete", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        AGICognitiveMemoryVector, "save",
        lambda vector: captured.update(index_embedding=vector.embedding) or 1,
    )

    index_state = indexer._milvus({
        "memory_id": "preference", "revision": 1, "user_id": "u1",
        "scope": "sophie_global", "agent_id": None,
        "memory_type": "preference", "level": 2, "title": "回答风格",
        "content": "用户偏好简洁回答", "status": "active",
    }, "upsert")

    selected, trace = service.recall("u1", "我偏好精炼的回答吗？", None)

    assert provider.calls == ["回答风格 用户偏好简洁回答", "我偏好精炼的回答吗？"]
    assert index_state == {"embedding": "semantic", "embedding_provider": "SynonymEmbedding"}
    assert captured["index_embedding"] == captured["embedding"]
    assert len(captured["embedding"]) == 1024
    assert captured["embedding"][7] == 1.0
    assert [item.memory_id for item in selected] == ["preference"]
    assert trace["embedding"] == {
        "mode": "semantic", "provider": "SynonymEmbedding",
    }
    candidate = next(item for item in trace["candidates"] if item["memory_id"] == "preference")
    assert candidate["source_ranks"]["dense"] == 1


def test_unavailable_provider_locks_to_explicit_local_fallback():
    indexer = MemoryIndexCoordinator(embedding_provider=UnavailableEmbedding())

    first = indexer.embed_text("项目北辰 发布日期")
    second = indexer.embed_text("项目北辰 发布日期")

    assert first.mode == second.mode == "fallback"
    assert first.provider == second.provider == "local_embedding"
    assert "offline" in first.fallback_reason
    assert first.vector == local_embedding("项目北辰 发布日期")
    assert len(first.vector) == 1024
    assert math.isclose(sum(value * value for value in first.vector), 1.0)


def test_recall_trace_discloses_fallback_instead_of_claiming_semantic(monkeypatch):
    service = CognitiveMemoryService(embedding_provider=UnavailableEmbedding())
    monkeypatch.setattr(service, "list", lambda *_args, **_kwargs: [_preference()])
    monkeypatch.setattr(service.neural, "activate", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(
        AGICognitiveMemoryVector, "scoped_search",
        lambda *_args, **_kwargs: [{"memory_id": "preference"}],
    )

    _selected, trace = service.recall("u1", "用户偏好简洁回答吗？", None)

    assert trace["embedding"]["mode"] == "fallback"
    assert trace["embedding"]["provider"] == "local_embedding"
    assert "offline" in trace["embedding"]["fallback_reason"]


def test_wrong_semantic_dimension_is_not_presented_as_semantic():
    class WrongDimension:
        def embed(self, _text):
            return [1.0, 0.0]

    result = MemoryIndexCoordinator(embedding_provider=WrongDimension()).embed_text("query")

    assert result.mode == "fallback"
    assert result.provider == "local_embedding"
    assert "embedding_dimension_mismatch" in result.fallback_reason
    assert len(result.vector) == 1024
