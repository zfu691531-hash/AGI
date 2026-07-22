import math
import json

import pytest

from AGI.agents.schemas import AgentDraft
from AGI.memory.indexing import local_embedding
from AGI.memory.neural_runtime import NeuralMemoryRuntime
from AGI.memory.schemas import MemoryCreate, MemoryRecord
from AGI.memory.service import CognitiveMemoryService
from AGI.models.db.cognitive_memory import (
    AGICognitiveMemory, AGIMemoryDreamRun, AGIMemoryForgetReceipt,
    AGIMemoryNeuralEvent, AGIMemoryOutbox, AGIMemoryProposalRow,
    AGIMemoryRevision, AGIMemoryGrantRow, AGIMemorySynapse,
)
from AGI.models.vdb.cognitive_memory_vector import AGICognitiveMemoryVector


def test_local_embedding_is_deterministic_and_normalized():
    first = local_embedding("项目北辰 发布日期")
    second = local_embedding("项目北辰 发布日期")
    assert first == second
    assert len(first) == 1024
    assert math.isclose(sum(value * value for value in first), 1.0)


def test_memory_scope_requires_agent_and_global_rejects_agent():
    with pytest.raises(ValueError, match="agent_id_required"):
        CognitiveMemoryService.validate_scope("agent_private", None)
    with pytest.raises(ValueError, match="global_memory_cannot_have_agent"):
        CognitiveMemoryService.validate_scope("sophie_global", "writer")


def test_sensitive_candidate_is_rejected_before_storage():
    service = CognitiveMemoryService()
    with pytest.raises(ValueError, match="sensitive_memory_rejected"):
        service.create("local-user", MemoryCreate(content="api_key: do-not-store"))


def test_sensitive_title_is_rejected_before_storage():
    service = CognitiveMemoryService()
    with pytest.raises(ValueError, match="sensitive_memory_rejected"):
        service.create("local-user", MemoryCreate(title="password is title-secret", content="普通正文"))


def test_sensitive_proposal_title_or_content_is_not_persisted():
    service = CognitiveMemoryService()
    assert service.propose("u1", None, "普通正文", title="Bearer title-secret-token") is None
    assert service.propose("u1", None, "OTP: 482913", title="普通标题") is None


def test_sensitive_edited_proposal_content_is_rejected(monkeypatch):
    row = type("Proposal", (), {
        "status": "pending", "agent_id": None, "proposed_level": 1,
        "proposed_type": "semantic", "proposed_title": "普通标题",
        "proposed_content": "普通正文", "confidence": .8,
        "source_message_id": None,
    })()
    monkeypatch.setattr(AGIMemoryProposalRow, "find_one_by", lambda **_kwargs: row)

    with pytest.raises(ValueError, match="sensitive_memory_rejected"):
        CognitiveMemoryService().decide(
            "u1", "p1", True, edited_content="密 码：edited-secret",
        )


def test_agent_recipe_has_usable_memory_defaults():
    draft = AgentDraft(agent_id="writer-agent", name="写作助手", personality={"instructions": "清晰写作"}, test_cases=("写标题",))
    assert draft.memory_policy.enabled is True
    assert draft.memory_policy.suggestion_enabled is True
    assert draft.memory_policy.max_recall == 8


def test_bootstrap_defaults_creates_all_six_editable_carriers(monkeypatch):
    service = CognitiveMemoryService()
    list_results = iter([[], ["initialized"]])
    created = []
    monkeypatch.setattr(service, "list", lambda *_args, **_kwargs: next(list_results))
    monkeypatch.setattr(service, "create", lambda user_id, request: created.append((user_id, request)))

    result = service.bootstrap_defaults("local-user", "writer-agent")

    assert result == ["initialized"]
    assert {request.memory_type for _, request in created} == {"working", "episodic", "semantic", "preference", "procedural", "dream"}
    assert all(request.scope == "agent_private" and request.agent_id == "writer-agent" for _, request in created)
    assert all(request.title.startswith("示例 ·") for _, request in created)


def test_autonomous_store_pins_scope_and_deduplicates(monkeypatch):
    service = CognitiveMemoryService()
    existing = type("Memory", (), {
        "memory_id": "m1", "memory_type": "preference", "content": "用户偏好简洁回答",
    })()
    monkeypatch.setattr(service, "list", lambda *_args, **_kwargs: [existing])

    item, action = service.autonomously_store(
        "u1", "writer", title="回答偏好", content="用户偏好简洁回答",
        memory_type="preference", level=2, importance=.8, confidence=.9,
    )

    assert item is existing
    assert action == "unchanged"


def test_neural_runtime_maps_engram_signals_across_multiple_centers():
    regions = NeuralMemoryRuntime.region_activation(
        "procedural", novelty=.7, goal_relevance=.82,
        emotional_salience=.3, reward_signal=.91, prediction_error=.88,
    )

    assert set(regions) == {
        "language", "thalamus", "prefrontal", "hippocampus", "amygdala",
        "basal_ganglia", "cerebellum", "neocortex", "default_mode",
    }
    assert regions["basal_ganglia"] == .91
    assert regions["cerebellum"] == .88
    assert regions["prefrontal"] == .82
    assert regions["language"] > 0 and regions["thalamus"] > 0


def test_offline_consolidation_activates_default_mode_network():
    regions = NeuralMemoryRuntime.region_activation("episodic", consolidation=True)

    assert regions["default_mode"] == .9
    assert regions["hippocampus"] >= .5


def _memory(memory_id: str, scope: str, agent_id=None, memory_type="semantic"):
    return MemoryRecord(
        memory_id=memory_id, user_id="u1", scope=scope, agent_id=agent_id,
        level=2, memory_type=memory_type, title=memory_id, content=memory_id,
    )


def test_deep_recall_uses_current_authorization_set_and_scrubs_trace(monkeypatch):
    service = CognitiveMemoryService()
    private = _memory("private", "agent_private", "writer")
    granted = _memory("global-granted", "sophie_global", memory_type="preference")
    calls = {}

    monkeypatch.setattr(service, "grants", lambda *_args: ("preference",))
    monkeypatch.setattr(
        service, "list",
        lambda _user, agent_id, **_kwargs: [private] if agent_id else [granted],
    )
    monkeypatch.setattr(
        AGICognitiveMemoryVector, "scoped_search",
        lambda *_args, **_kwargs: [{"memory_id": "private"}],
    )
    monkeypatch.setattr(service.neural, "activate", lambda *_args, **_kwargs: {})

    class FakeNeo4j:
        def run(self, query, params):
            calls.update(query=query, params=params)
            return [
                {"source": "private", "concept": "ok", "related": "global-granted"},
                {"source": "private", "concept": "leak", "related": "other-agent-secret"},
            ]

        def close(self):
            pass

    monkeypatch.setattr("AGI.memory.service.Neo4jClient", FakeNeo4j)

    _, trace = service.recall("u1", "偏好", "writer", mode="deep")

    assert set(calls["params"]["authorized_ids"]) == {"private", "global-granted"}
    assert "related.memory_id IN $authorized_ids" in calls["query"]
    assert "m.user_id=$user" in calls["query"]
    assert trace["graph_links"] == [
        {"source": "private", "concept": "ok", "related": "global-granted"}
    ]
    assert "other-agent-secret" not in json.dumps(trace)


def test_service_recall_rejects_unanchored_candidate_before_neural_activation(monkeypatch):
    service = CognitiveMemoryService()
    unrelated = _memory("birthday", "sophie_global")
    unrelated.content = "用户生日是五月一日"
    unrelated.importance = .95
    activated = {}

    monkeypatch.setattr(service, "list", lambda *_args, **_kwargs: [unrelated])
    monkeypatch.setattr(
        AGICognitiveMemoryVector, "scoped_search",
        lambda *_args, **_kwargs: [{"memory_id": "birthday"}],
    )
    monkeypatch.setattr(
        service.neural, "activate",
        lambda _user, _agent, memories, **_kwargs: activated.setdefault(
            "ids", [item.memory_id for item in memories]
        ) or {},
    )

    selected, trace = service.recall("u1", "设计方案应该按什么顺序讲？", None)

    assert selected == []
    assert activated["ids"] == []
    rejected = next(item for item in trace["rejections"] if item["memory_id"] == "birthday")
    assert "no_query_anchor_binding" in rejected["rejection_reasons"]


def test_service_recall_uses_deterministic_fallback_when_vector_provider_fails(monkeypatch):
    service = CognitiveMemoryService()
    preference = _memory("preference", "sophie_global", memory_type="preference")
    preference.content = "用户偏好简洁回答"
    activated = {}

    monkeypatch.setattr(service, "list", lambda *_args, **_kwargs: [preference])
    monkeypatch.setattr(
        AGICognitiveMemoryVector, "scoped_search",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("provider offline")),
    )
    monkeypatch.setattr(
        service.neural, "activate",
        lambda _user, _agent, memories, **_kwargs: activated.setdefault(
            "ids", [item.memory_id for item in memories]
        ) or {},
    )

    selected, trace = service.recall("u1", "用户偏好简洁回答吗？", None)

    assert [item.memory_id for item in selected] == ["preference"]
    assert activated["ids"] == ["preference"]
    candidate = next(item for item in trace["candidates"] if item["memory_id"] == "preference")
    assert candidate["source_ranks"] == {"entity": 1}
    assert candidate["accepted"] is True


def test_service_recall_does_not_expand_synapse_to_unauthorized_memory(monkeypatch):
    service = CognitiveMemoryService()
    seed = _memory("seed", "agent_private", "writer", memory_type="preference")
    seed.content = "用户偏好简洁回答"

    class Edge:
        source_memory_id = "seed"
        target_memory_id = "other-agent-secret"
        relation_type = "supports"
        weight = 1.0
        polarity = 1
        user_id = "u1"
        agent_id = "writer"

    class FakeNeo4j:
        def run(self, *_args, **_kwargs):
            return []

        def close(self):
            pass

    monkeypatch.setattr(service, "grants", lambda *_args: ())
    monkeypatch.setattr(service, "list", lambda *_args, **_kwargs: [seed])
    monkeypatch.setattr(
        AGICognitiveMemoryVector, "scoped_search",
        lambda *_args, **_kwargs: [{"memory_id": "seed"}],
    )
    monkeypatch.setattr(AGIMemorySynapse, "find_by", lambda **_kwargs: [Edge()])
    monkeypatch.setattr("AGI.memory.service.Neo4jClient", FakeNeo4j)
    monkeypatch.setattr(service.neural, "activate", lambda *_args, **_kwargs: {})

    selected, trace = service.recall("u1", "用户偏好简洁回答吗？", "writer", mode="deep")

    assert [item.memory_id for item in selected] == ["seed"]
    assert trace["fusion"]["sources"]["synapse"] == 0
    assert "other-agent-secret" not in json.dumps(trace)


def test_hard_forget_erases_content_derivatives_and_keeps_content_free_receipt(monkeypatch):
    service = CognitiveMemoryService()

    class FakeRow:
        def __init__(self, **fields):
            self.__dict__.update(fields)
            self.deleted = False

        def delete(self):
            self.deleted = True
            return True

        def update(self, **fields):
            self.__dict__.update(fields)
            return True

    record = FakeRow(memory_id="m-secret", user_id="u1", scope="sophie_global", agent_id=None, content="private words")
    revision = FakeRow(content="private words")
    proposal = FakeRow(proposed_content="private words", confirmed_memory_id="m-secret")
    outbox = FakeRow(payload_json='{"content":"private words"}')
    event = FakeRow(memory_ids_json='["m-secret"]')
    dream = FakeRow(summary_json=json.dumps({
        "suggestions": [{"source_memory_ids": ["m-secret"], "content": "private words"}],
        "neural": {"corticalized_memory_ids": ["m-secret", "m-safe"]},
    }))
    receipts = []

    monkeypatch.setattr(AGICognitiveMemory, "find_one_by", lambda **_kwargs: record)
    monkeypatch.setattr(AGIMemoryRevision, "find_by", lambda **_kwargs: [revision])
    monkeypatch.setattr(AGIMemoryProposalRow, "find_by", lambda **_kwargs: [proposal])
    monkeypatch.setattr(AGIMemoryOutbox, "find_by", lambda **_kwargs: [outbox])
    monkeypatch.setattr(AGIMemoryDreamRun, "find_by", lambda **_kwargs: [dream])
    monkeypatch.setattr(AGIMemoryNeuralEvent, "find_by", lambda **_kwargs: [event])
    monkeypatch.setattr(service.indexer, "hard_delete", lambda *_args: {"milvus": "deleted", "neo4j": "deleted"})
    monkeypatch.setattr(service.neural, "forget", lambda *_args: None)
    monkeypatch.setattr(AGIMemoryForgetReceipt, "save", lambda self: receipts.append(self) or 1)

    result = service.hard_forget("u1", "m-secret")

    assert all(item.deleted for item in (record, revision, proposal, outbox, event))
    assert "private words" not in dream.summary_json
    assert "m-secret" not in dream.summary_json
    assert result["mode"] == "hard" and result["forgotten"] is True
    receipt_dump = receipts[0].model_dump_json()
    assert "private words" not in receipt_dump
    assert "m-secret" not in receipt_dump


def test_hard_forget_fails_closed_when_external_index_delete_fails(monkeypatch):
    service = CognitiveMemoryService()

    class Record:
        memory_id = "m1"; user_id = "u1"; scope = "sophie_global"; agent_id = None
        deleted = False
        def delete(self):
            self.deleted = True
            return True

    record = Record()
    monkeypatch.setattr(AGICognitiveMemory, "find_one_by", lambda **_kwargs: record)
    monkeypatch.setattr(service.indexer, "hard_delete", lambda *_args: (_ for _ in ()).throw(RuntimeError("index down")))

    with pytest.raises(RuntimeError, match="index down"):
        service.hard_forget("u1", "m1")
    assert record.deleted is False


def test_revoking_grant_prunes_agent_synapses_to_global_category(monkeypatch):
    service = CognitiveMemoryService()

    class FakeRow:
        revision = 1
        def __init__(self, source=None, target=None):
            self.source_memory_id = source
            self.target_memory_id = target
            self.deleted = False
        def update(self, **_fields):
            return True
        def delete(self):
            self.deleted = True
            return True

    grant = FakeRow()
    global_preference = type("Memory", (), {"memory_id": "g-pref"})()
    revoked_edge = FakeRow("private", "g-pref")
    safe_edge = FakeRow("private", "private-2")
    monkeypatch.setattr(AGIMemoryGrantRow, "find_one_by", lambda **_kwargs: grant)
    monkeypatch.setattr(AGICognitiveMemory, "find_by", lambda **_kwargs: [global_preference])
    monkeypatch.setattr(AGIMemorySynapse, "find_by", lambda **_kwargs: [revoked_edge, safe_edge])

    service.set_grant("u1", "writer", "preference", False)

    assert revoked_edge.deleted is True
    assert safe_edge.deleted is False
