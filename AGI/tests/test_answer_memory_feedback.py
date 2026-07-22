import json
from types import SimpleNamespace

import pytest

from AGI.memory.service import CognitiveMemoryService
from AGI.memory.schemas import AnswerFeedbackRequest
from AGI.models.db.cognitive_memory import AGIMemorySessionScope
from AGI.models.db.message import AGIMessage
from AGI.services.chat_service import AGIChatService
from AGI.services.memory_extraction_service import MemoryCandidate


class Message:
    def __init__(self, runtime, *, user_id="u1", message_uuid="answer-1"):
        self.user_id = user_id
        self.message_uuid = message_uuid
        self.session_uuid = "s1"
        self.role = "assistant"
        self.metadata_json = json.dumps(runtime)
        self.update_count = 0

    def update(self, **fields):
        self.__dict__.update(fields)
        self.update_count += 1
        return True


def trace(ids, pairs=()):
    return {
        "memory": {
            "accepted_memory_ids": ids,
            "recalled": [
                {"memory_id": memory_id, "used_in_prompt": True}
                for memory_id in ids
            ],
            "attribution_pairs": list(pairs),
        },
    }


class Neural:
    def __init__(self):
        self.calls = []

    def feedback(self, user_id, agent_id, memory_ids, **kwargs):
        self.calls.append((user_id, agent_id, memory_ids, kwargs))
        return {
            "outcome": kwargs["outcome"], "reward": kwargs.get("reward", 0),
            "synapses_changed": len(kwargs.get("evidence_pairs") or []),
            "changes": [], "memory_ids": memory_ids, "regions": {},
        }


def install_message(monkeypatch, message, *, agent_id=None):
    monkeypatch.setattr(
        AGIMessage, "find_one_by",
        lambda **kwargs: message if kwargs.get("user_id") == message.user_id else None,
    )
    monkeypatch.setattr(
        AGIMemorySessionScope, "find_one_by",
        lambda **_kwargs: SimpleNamespace(agent_id=agent_id),
    )


def memory(memory_id, *, agent_id=None):
    return SimpleNamespace(memory_id=memory_id, status="active", agent_id=agent_id)


def test_answer_feedback_rejects_other_users_message(monkeypatch):
    message = Message(trace(["m1"]))
    install_message(monkeypatch, message)

    with pytest.raises(KeyError):
        CognitiveMemoryService(neural=Neural()).answer_feedback("other-user", "answer-1", "success")


def test_feedback_contract_does_not_accept_client_memory_ids():
    with pytest.raises(Exception):
        AnswerFeedbackRequest(outcome="success", memory_ids=["forged"])


def test_answer_feedback_ignores_forged_trace_ids_and_uses_saved_agent_scope(monkeypatch):
    message = Message({"agent_id": "writer", **trace(["m1", "forged"])})
    install_message(monkeypatch, message, agent_id="writer")
    neural = Neural()
    service = CognitiveMemoryService(neural=neural)
    monkeypatch.setattr(service, "authorized_memories", lambda *_args: {"m1": memory("m1", agent_id="writer")})

    result = service.answer_feedback("u1", "answer-1", "success")

    assert neural.calls[0][1:3] == ("writer", ["m1"])
    assert result["trace"]["authorized_count"] == 1
    assert result["trace"]["rejected_count"] == 1
    assert "forged" not in json.dumps(result)


def test_duplicate_feedback_is_idempotent_and_does_not_reinforce_twice(monkeypatch):
    message = Message(trace(["m1"]))
    install_message(monkeypatch, message)
    neural = Neural()
    service = CognitiveMemoryService(neural=neural)
    monkeypatch.setattr(service, "authorized_memories", lambda *_args: {"m1": memory("m1")})

    first = service.answer_feedback("u1", "answer-1", "success")
    second = service.answer_feedback("u1", "answer-1", "success")

    assert first["idempotent"] is False
    assert second["idempotent"] is True and second["changed"] is False
    assert len(neural.calls) == 1
    assert message.update_count == 1


def test_success_without_graph_or_synapse_attribution_passes_no_edge_pairs(monkeypatch):
    message = Message(trace(["m1", "m2"]))
    install_message(monkeypatch, message)
    neural = Neural()
    service = CognitiveMemoryService(neural=neural)
    monkeypatch.setattr(service, "authorized_memories", lambda *_args: {
        "m1": memory("m1"), "m2": memory("m2"),
    })

    result = service.answer_feedback("u1", "answer-1", "success")

    assert neural.calls[0][3]["evidence_pairs"] == []
    assert result["trace"]["synapses_changed"] == 0


def test_only_explicit_graph_or_synapse_pairs_are_forwarded(monkeypatch):
    pairs = [
        {"source": "m1", "target": "m2", "source_kind": "synapse", "relation_type": "SUPPORTS"},
        {"source": "m1", "target": "m2", "source_kind": "client", "relation_type": "SUPPORTS"},
    ]
    message = Message(trace(["m1", "m2"], pairs))
    install_message(monkeypatch, message)
    neural = Neural()
    service = CognitiveMemoryService(neural=neural)
    monkeypatch.setattr(service, "authorized_memories", lambda *_args: {
        "m1": memory("m1"), "m2": memory("m2"),
    })

    service.answer_feedback("u1", "answer-1", "correction")

    forwarded = neural.calls[0][3]["evidence_pairs"]
    assert len(forwarded) == 1 and forwarded[0]["source_kind"] == "synapse"


def test_provisional_candidate_with_valid_evidence_creates_pending_proposal(monkeypatch):
    candidate = MemoryCandidate(
        should_remember=True, intent="store", content="用户偏好中文回答",
        title="语言偏好", memory_type="preference", level=2,
        evidence_spans=["偏好中文"], review_status="provisional", confidence=.7,
    )
    service = AGIChatService.__new__(AGIChatService)
    proposed = []
    service.cognitive_memory = SimpleNamespace(
        propose=lambda *args, **kwargs: proposed.append((args, kwargs)) or SimpleNamespace(proposal_id="p1")
    )
    monkeypatch.setattr(
        "AGI.services.chat_service.MemoryExtractionService",
        lambda **_kwargs: SimpleNamespace(extract=lambda *_args: candidate),
    )

    result = service._active_memory_update(
        "u1", None, SimpleNamespace(content="我偏好中文", message_uuid="user-1", session_uuid="s1"),
        "好的", SimpleNamespace(agent_version=None), SimpleNamespace(),
    )

    assert result["proposal_id"] == "p1" and result["proposal_created"] is True
    assert len(proposed) == 1


def test_empty_degraded_candidate_does_not_create_empty_proposal(monkeypatch):
    candidate = MemoryCandidate(
        should_remember=False, review_status="provisional", verdict="PROVISIONAL",
    )
    service = AGIChatService.__new__(AGIChatService)
    service.cognitive_memory = SimpleNamespace(
        propose=lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not propose"))
    )
    monkeypatch.setattr(
        "AGI.services.chat_service.MemoryExtractionService",
        lambda **_kwargs: SimpleNamespace(extract=lambda *_args: candidate),
    )

    result = service._active_memory_update(
        "u1", None, SimpleNamespace(content="普通问题", message_uuid="user-1", session_uuid="s1"),
        "普通回答", SimpleNamespace(agent_version=None), SimpleNamespace(),
    )

    assert result["proposal_created"] is False and result["proposal_id"] is None


def test_confirmed_correction_records_feedback_for_recalled_old_memory(monkeypatch):
    candidate = MemoryCandidate(
        should_remember=True, intent="correct", content="现在住杭州", title="居住地",
        memory_type="semantic", level=2, evidence_spans=["现在住杭州"],
        review_status="confirmed", verdict="ACCEPT", importance=.9, confidence=.9,
    )
    service = AGIChatService.__new__(AGIChatService)
    feedback_calls = []
    proposal = SimpleNamespace(proposal_id="proposal-new")
    service.cognitive_memory = SimpleNamespace(
        propose=lambda *_args, **_kwargs: proposal,
        feedback=lambda *args, **kwargs: feedback_calls.append((args, kwargs)) or {"memory_ids": ["old"]},
    )
    monkeypatch.setattr(
        "AGI.services.chat_service.MemoryExtractionService",
        lambda **_kwargs: SimpleNamespace(extract=lambda *_args: candidate),
    )

    result = service._active_memory_update(
        "u1", None,
        SimpleNamespace(content="我现在住杭州", message_uuid="user-1", session_uuid="s1"),
        "已更正", SimpleNamespace(agent_version=None), SimpleNamespace(),
        memory_trace={
            "accepted_memory_ids": ["old"],
            "recalled": [{"memory_id": "old", "used_in_prompt": True}],
            "attribution_pairs": [],
        },
    )

    assert result["action"] == "review_required"
    assert result["proposal_id"] == "proposal-new"
    assert feedback_calls[0][0][2] == ["old"]
    assert feedback_calls[0][1]["outcome"] == "correction"
