"""Transactional source-of-truth mutations for cognitive memory.

External indexes are intentionally not part of the SQL transaction. The same
transaction commits the authoritative record, immutable revision and a stable
outbox event; Milvus/Neo4j can then fail and retry without losing the memory.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import dataclass
from typing import Any, Mapping

from AGI.models.db.cognitive_memory import AGICognitiveMemory, AGIMemoryOutbox


def memory_event_id(memory_id: str, revision: int, event_type: str) -> str:
    value = f"cognitive-memory:{memory_id}:{int(revision)}:{event_type}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def public_index_status(milvus: str, neo4j: str) -> str:
    statuses = {milvus, neo4j}
    if statuses == {"synced"}:
        return "synced"
    if "failed" in statuses:
        return "degraded"
    return "pending"


@dataclass(frozen=True)
class MutationResult:
    memory_id: str
    revision: int
    event_id: str


class AuthoritativeMemoryWriter:
    """Commit record + revision + deterministic outbox in one MySQL transaction."""

    record_fields = (
        "memory_id", "user_id", "scope", "agent_id", "level", "memory_type",
        "title", "content", "status", "importance", "confidence",
        "source_session_id", "source_message_id", "revision",
    )

    def __init__(self, db=None):
        self.db = db or AGICognitiveMemory.get_db_connection()

    @staticmethod
    def _payload(data: Mapping[str, Any]) -> str:
        return json.dumps(dict(data), ensure_ascii=False, sort_keys=True, default=str)

    @staticmethod
    def _revision_id(memory_id: str, revision: int) -> str:
        return hashlib.sha256(f"revision:{memory_id}:{revision}".encode()).hexdigest()

    def _transaction(self, statements: list[tuple[str, tuple]]) -> None:
        with self.db.get_connection_for_transaction() as conn:
            try:
                with conn.cursor() as cursor:
                    for sql, params in statements:
                        cursor.execute(sql, params)
                        if sql.lstrip().upper().startswith("UPDATE") and cursor.rowcount != 1:
                            raise RuntimeError("memory_revision_conflict")
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def create(self, data: Mapping[str, Any]) -> MutationResult:
        record = {key: data.get(key) for key in self.record_fields}
        record["status"] = record.get("status") or "active"
        record["revision"] = int(record.get("revision") or 1)
        memory_id, revision = str(record["memory_id"]), record["revision"]
        event_id = memory_event_id(memory_id, revision, "upsert")
        columns = ",".join(self.record_fields)
        placeholders = ",".join(["%s"] * len(self.record_fields))
        self._transaction([
            (f"INSERT INTO agi_memory_records ({columns}) VALUES ({placeholders})",
             tuple(record[key] for key in self.record_fields)),
            ("INSERT INTO agi_memory_revisions "
             "(revision_id,memory_id,revision_number,title,content,change_reason) VALUES (%s,%s,%s,%s,%s,%s)",
             (self._revision_id(memory_id, revision), memory_id, revision, record.get("title"), record["content"], "created")),
            ("INSERT INTO agi_memory_outbox "
             "(event_id,memory_id,event_type,payload_json) VALUES (%s,%s,%s,%s) "
             "ON DUPLICATE KEY UPDATE event_id=VALUES(event_id)",
             (event_id, memory_id, "upsert", self._payload(record))),
        ])
        return MutationResult(memory_id, revision, event_id)

    def update(self, current: Mapping[str, Any], changes: Mapping[str, Any], reason: str = "user_edit") -> MutationResult:
        expected = int(current["revision"])
        revision = expected + 1
        updated = dict(current)
        updated.update(changes)
        updated["revision"] = revision
        memory_id = str(current["memory_id"])
        assignments = list(changes) + ["revision"]
        event_type = "delete" if updated.get("status") == "deleted" else "upsert"
        event_id = memory_event_id(memory_id, revision, event_type)
        self._transaction([
            ("UPDATE agi_memory_records SET " + ",".join(f"{key}=%s" for key in assignments)
             + " WHERE memory_id=%s AND user_id=%s AND revision=%s AND status<>'deleted'",
             tuple(updated[key] for key in assignments) + (memory_id, current["user_id"], expected)),
            ("INSERT INTO agi_memory_revisions "
             "(revision_id,memory_id,revision_number,title,content,change_reason) VALUES (%s,%s,%s,%s,%s,%s)",
             (self._revision_id(memory_id, revision), memory_id, revision, updated.get("title"), updated["content"], reason)),
            ("INSERT INTO agi_memory_outbox "
             "(event_id,memory_id,event_type,payload_json) VALUES (%s,%s,%s,%s) "
             "ON DUPLICATE KEY UPDATE event_id=VALUES(event_id)",
             (event_id, memory_id, event_type, self._payload(updated))),
        ])
        return MutationResult(memory_id, revision, event_id)

    def outbox(self, event_id: str) -> AGIMemoryOutbox:
        row = AGIMemoryOutbox.find_one_by(event_id=event_id)
        if not row:
            raise RuntimeError("memory_outbox_missing_after_commit")
        return row


class DreamSuggestionClaims:
    """Persisted suggestion state machine, with a per-process contention guard."""

    _locks: dict[str, threading.Lock] = {}
    _guard = threading.Lock()

    @classmethod
    def lock(cls, run_id: str, suggestion_index: int) -> threading.Lock:
        key = f"{run_id}:{suggestion_index}"
        with cls._guard:
            return cls._locks.setdefault(key, threading.Lock())

    @staticmethod
    def claim(summary: dict, suggestion_index: int, claim_token: str | None = None,
              target_memory_id: str | None = None) -> tuple[dict, str]:
        suggestions = summary.get("suggestions", [])
        if suggestion_index < 0 or suggestion_index >= len(suggestions):
            raise ValueError("dream_suggestion_not_found")
        suggestion = suggestions[suggestion_index]
        if suggestion.get("status") == "accepted":
            return suggestion, "accepted"
        if suggestion.get("status") != "pending":
            raise ValueError("dream_suggestion_already_decided")
        token = claim_token or uuid.uuid4().hex
        suggestion["status"] = "accepting"
        suggestion["claim_token"] = token
        if target_memory_id:
            suggestion["target_memory_id"] = target_memory_id
        return suggestion, token

    @staticmethod
    def complete(summary: dict, suggestion_index: int, claim_token: str, memory_id: str) -> dict:
        suggestion = summary["suggestions"][suggestion_index]
        if suggestion.get("status") != "accepting" or suggestion.get("claim_token") != claim_token:
            raise RuntimeError("dream_suggestion_claim_lost")
        suggestion["status"] = "accepted"
        suggestion["created_memory_id"] = memory_id
        suggestion.pop("claim_token", None)
        return suggestion

    @staticmethod
    def release(summary: dict, suggestion_index: int, claim_token: str) -> None:
        suggestion = summary["suggestions"][suggestion_index]
        if suggestion.get("status") == "accepting" and suggestion.get("claim_token") == claim_token:
            suggestion["status"] = "pending"
            suggestion.pop("claim_token", None)
