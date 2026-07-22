import json
from contextlib import contextmanager

import pytest

from AGI.memory.coordination import (
    AuthoritativeMemoryWriter, DreamSuggestionClaims, memory_event_id,
    public_index_status,
)
from AGI.memory.indexing import MemoryIndexCoordinator
from AGI.memory.schemas import MemoryRecord
from AGI.memory.service import CognitiveMemoryService
from AGI.models.db.cognitive_memory import AGIMemoryDreamRun
from AGI.models.vdb.cognitive_memory_vector import AGICognitiveMemoryVector


class FakeCursor:
    def __init__(self, update_rowcount=1):
        self.statements = []
        self.rowcount = 1
        self.update_rowcount = update_rowcount

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql, params):
        self.statements.append((sql, params))
        self.rowcount = self.update_rowcount if sql.lstrip().upper().startswith("UPDATE") else 1


class FakeConnection:
    def __init__(self, update_rowcount=1):
        self.cursor_value = FakeCursor(update_rowcount)
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self.cursor_value

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class FakeDB:
    def __init__(self, update_rowcount=1):
        self.connection = FakeConnection(update_rowcount)

    @contextmanager
    def get_connection_for_transaction(self):
        yield self.connection


def record(revision=1):
    return {
        "memory_id": "m1", "user_id": "u1", "scope": "sophie_global",
        "agent_id": None, "level": 2, "memory_type": "semantic",
        "title": "标题", "content": "正文", "status": "active",
        "importance": .7, "confidence": .8, "source_session_id": None,
        "source_message_id": "msg1", "revision": revision,
    }


def test_authoritative_create_commits_record_revision_and_stable_outbox_together():
    db = FakeDB()
    writer = AuthoritativeMemoryWriter(db)

    result = writer.create(record())

    assert db.connection.commits == 1 and db.connection.rollbacks == 0
    assert len(db.connection.cursor_value.statements) == 3
    assert result.event_id == memory_event_id("m1", 1, "upsert")
    outbox_sql, outbox_params = db.connection.cursor_value.statements[-1]
    assert "ON DUPLICATE KEY" in outbox_sql
    assert outbox_params[:3] == (result.event_id, "m1", "upsert")


def test_authoritative_update_rolls_back_on_optimistic_revision_conflict():
    db = FakeDB(update_rowcount=0)
    writer = AuthoritativeMemoryWriter(db)

    with pytest.raises(RuntimeError, match="memory_revision_conflict"):
        writer.update(record(), {"content": "新正文"})

    assert db.connection.commits == 0 and db.connection.rollbacks == 1


class FakeOutbox:
    def __init__(self, milvus="pending", neo4j="pending"):
        self.payload_json = json.dumps(record())
        self.event_type = "upsert"
        self.memory_id = "m1"
        self.milvus_status = milvus
        self.neo4j_status = neo4j
        self.attempts = 0
        self.last_error = None

    def update(self, **fields):
        self.__dict__.update(fields)
        return True


def test_duplicate_outbox_processing_skips_already_synced_backends(monkeypatch):
    indexer = MemoryIndexCoordinator(embedding_provider=object())
    row = FakeOutbox()
    calls = {"milvus": 0, "neo4j": 0}
    monkeypatch.setattr(indexer, "_milvus", lambda *_args: calls.__setitem__("milvus", calls["milvus"] + 1) or {"embedding": "semantic"})
    monkeypatch.setattr(indexer, "_neo4j", lambda *_args: calls.__setitem__("neo4j", calls["neo4j"] + 1))

    indexer.process(row)
    indexer.process(row)

    assert calls == {"milvus": 1, "neo4j": 1}
    assert row.milvus_status == row.neo4j_status == "synced"
    assert indexer.index_state("m1")["status"] == "synced"


def test_milvus_delete_failure_is_not_swallowed_or_marked_synced(monkeypatch):
    indexer = MemoryIndexCoordinator(embedding_provider=object())
    row = FakeOutbox()
    saves = []
    monkeypatch.setattr(AGICognitiveMemoryVector, "delete", lambda *_args: (_ for _ in ()).throw(RuntimeError("delete unavailable")))
    monkeypatch.setattr(AGICognitiveMemoryVector, "save", lambda value: saves.append(value))
    monkeypatch.setattr(indexer, "_neo4j", lambda *_args: None)

    state = indexer.process(row)

    assert state["milvus"] == "failed"
    assert row.milvus_status == "failed"
    assert saves == []
    assert indexer.index_state("m1")["status"] == "degraded"


def test_public_index_status_never_calls_partial_success_synced():
    assert public_index_status("pending", "pending") == "pending"
    assert public_index_status("synced", "pending") == "pending"
    assert public_index_status("failed", "synced") == "degraded"
    assert public_index_status("synced", "synced") == "synced"


def test_dream_accept_is_idempotent_and_does_not_create_twice(monkeypatch):
    summary = {"suggestions": [{
        "status": "pending", "target_level": 3, "title": "规律", "content": "稳定规律",
    }]}

    class DreamRow:
        agent_id = None
        status = "review_required"
        summary_json = json.dumps(summary, ensure_ascii=False)

        def update(self, **fields):
            self.__dict__.update(fields)
            return True

    row = DreamRow()
    memory = MemoryRecord(
        memory_id="target", user_id="u1", scope="sophie_global", level=3,
        memory_type="semantic", title="规律", content="稳定规律",
    )
    service = CognitiveMemoryService()
    creates = []
    monkeypatch.setattr(AGIMemoryDreamRun, "find_one_by", lambda **_kwargs: row)
    monkeypatch.setattr(service, "_create", lambda *_args, **_kwargs: creates.append(1) or memory)
    monkeypatch.setattr(service, "get", lambda *_args, **_kwargs: memory)

    first = service.accept_dream("u1", "run1", 0)
    second = service.accept_dream("u1", "run1", 0)

    assert first["memory"]["memory_id"] == second["memory"]["memory_id"] == "target"
    assert creates == [1]
    assert json.loads(row.summary_json)["suggestions"][0]["status"] == "accepted"


def test_dream_claim_release_only_matches_owner_token():
    summary = {"suggestions": [{"status": "pending"}]}
    _suggestion, token = DreamSuggestionClaims.claim(summary, 0, "owner")
    DreamSuggestionClaims.release(summary, 0, "other")
    assert summary["suggestions"][0]["status"] == "accepting"
    DreamSuggestionClaims.release(summary, 0, token)
    assert summary["suggestions"][0]["status"] == "pending"
