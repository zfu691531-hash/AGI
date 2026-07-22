import hashlib
import json
import math
import re
from dataclasses import dataclass

from AGI.config import agi_settings
from AGI.memory.coordination import memory_event_id, public_index_status
from AGI.models.db.cognitive_memory import AGIMemoryOutbox
from AGI.models.vdb.cognitive_memory_vector import AGICognitiveMemoryVector
from AGI.providers.embedding_provider import EmbeddingProvider, configured_embedding_provider
from Base.Client.neo4jClient import Neo4jClient


def local_embedding(text: str, dim: int = 1024) -> list[float]:
    """Deterministic lexical fallback. It is deliberately not labelled semantic."""
    values = [0.0] * dim
    tokens = re.findall(r"[\w\u4e00-\u9fff]+", (text or "").lower())
    for token in tokens:
        digest = hashlib.sha256(token.encode()).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        values[idx] += -1.0 if digest[4] & 1 else 1.0
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    return [value / norm for value in values]


@dataclass(frozen=True)
class EmbeddingResult:
    vector: list[float]
    mode: str
    provider: str
    fallback_reason: str | None = None


class MemoryIndexCoordinator:
    """Owns the one embedder shared by memory indexing and querying.

    Once a semantic provider fails, this coordinator locks to the deterministic
    lexical fallback for its lifetime. This prevents writes and queries in one
    runtime from silently crossing incompatible vector spaces.
    """

    def __init__(self, embedding_provider: EmbeddingProvider | None = None):
        self._fallback_reason: str | None = None
        self._embedding_provider = embedding_provider
        if self._embedding_provider is None:
            try:
                self._embedding_provider = configured_embedding_provider(
                    agi_settings.memory_embedding_provider,
                    model=agi_settings.memory_embedding_model,
                    ollama_url=agi_settings.memory_embedding_ollama_url,
                    timeout_seconds=agi_settings.memory_embedding_timeout_seconds,
                )
            except Exception as exc:
                self._fallback_reason = f"{type(exc).__name__}:{exc}"
        self._index_states: dict[str, dict[str, str]] = {}

    @property
    def embedding_mode(self) -> str:
        return "fallback" if self._fallback_reason or self._embedding_provider is None else "semantic"

    def embed_text(self, text: str) -> EmbeddingResult:
        if self._embedding_provider is not None and self._fallback_reason is None:
            try:
                vector = [float(value) for value in self._embedding_provider.embed(text)]
                if len(vector) != agi_settings.embedding_dim:
                    raise RuntimeError("embedding_dimension_mismatch")
                return EmbeddingResult(
                    vector=vector,
                    mode="semantic",
                    provider=type(self._embedding_provider).__name__,
                )
            except Exception as exc:
                self._fallback_reason = f"{type(exc).__name__}:{exc}"
        return EmbeddingResult(
            vector=local_embedding(text, agi_settings.embedding_dim),
            mode="fallback",
            provider="local_embedding",
            fallback_reason=self._fallback_reason or "semantic_provider_unconfigured",
        )

    def index_state(self, memory_id: str) -> dict[str, str]:
        state = dict(self._index_states.get(memory_id, {"milvus": "pending", "neo4j": "pending", "embedding": self.embedding_mode}))
        state["status"] = public_index_status(state.get("milvus", "pending"), state.get("neo4j", "pending"))
        return state

    def enqueue(self, memory: dict, event_type: str = "upsert") -> AGIMemoryOutbox:
        event_id = memory_event_id(memory["memory_id"], int(memory.get("revision") or 1), event_type)
        row = AGIMemoryOutbox.find_one_by(event_id=event_id)
        if row is None:
            candidate = AGIMemoryOutbox(event_id=event_id, memory_id=memory["memory_id"], event_type=event_type, payload_json=json.dumps(memory, ensure_ascii=False, sort_keys=True, default=str))
            if candidate.save() < 0:
                row = AGIMemoryOutbox.find_one_by(event_id=event_id)
                if row is None:
                    raise RuntimeError("memory_outbox_write_failed")
            else:
                row = candidate
        self.process(row)
        return row

    def process(self, row: AGIMemoryOutbox) -> dict[str, str]:
        payload = json.loads(row.payload_json)
        states = {"milvus": "synced", "neo4j": "synced", "embedding": self.embedding_mode}
        if row.milvus_status == "synced":
            states["milvus"] = "synced"
        else:
            try:
                embedding_state = self._milvus(payload, row.event_type)
                if embedding_state:
                    states.update(embedding_state)
            except Exception as exc:
                states["milvus"] = "failed"
                states["embedding"] = self.embedding_mode
                if self._fallback_reason:
                    states["embedding_fallback_reason"] = self._fallback_reason
                row.update(milvus_status="failed", last_error=str(exc)[:1000], attempts=row.attempts + 1)
            else:
                row.update(milvus_status="synced", attempts=row.attempts + 1)
        if row.neo4j_status == "synced":
            states["neo4j"] = "synced"
        else:
            try:
                self._neo4j(payload, row.event_type)
            except Exception as exc:
                states["neo4j"] = "failed"; row.update(neo4j_status="failed", last_error=str(exc)[:1000])
            else:
                row.update(neo4j_status="synced")
        self._index_states[payload["memory_id"]] = states
        return states

    def retry_pending(self, limit: int = 100) -> int:
        rows = AGIMemoryOutbox.get_all(limit=limit, order_by="created_at", order="ASC")
        count = 0
        for row in rows:
            if row.milvus_status != "synced" or row.neo4j_status != "synced":
                self.process(row); count += 1
        return count

    @staticmethod
    def hard_delete(memory_id: str, user_id: str) -> dict[str, str]:
        """Synchronously erase external indexes without persisting memory content."""
        states: dict[str, str] = {}
        expr = f'memory_id == "{AGICognitiveMemoryVector.esc(memory_id)}"'
        try:
            AGICognitiveMemoryVector.delete(expr)
            states["milvus"] = "deleted"
        except Exception as exc:
            states["milvus"] = f"failed:{type(exc).__name__}"
        client = None
        try:
            client = Neo4jClient()
            client.run(
                "MATCH (m:SophieMemory {memory_id:$id, user_id:$user}) "
                "DETACH DELETE m RETURN count(m) AS removed",
                {"id": memory_id, "user": user_id},
            )
            states["neo4j"] = "deleted"
        except Exception as exc:
            states["neo4j"] = f"failed:{type(exc).__name__}"
        finally:
            if client is not None:
                client.close()
        failures = [name for name, status in states.items() if status.startswith("failed:")]
        if failures:
            raise RuntimeError(f'hard_forget_index_failed:{",".join(failures)}')
        return states

    def _milvus(self, memory: dict, event_type: str):
        expr = f'memory_id == "{AGICognitiveMemoryVector.esc(memory["memory_id"])}"'
        AGICognitiveMemoryVector.delete(expr)
        if event_type == "delete" or memory.get("status") != "active":
            return {"embedding": self.embedding_mode}
        embedded = self.embed_text(f'{memory.get("title", "")} {memory["content"]}')
        AGICognitiveMemoryVector(
            memory_id=memory["memory_id"], revision=memory.get("revision", 1), user_id=memory["user_id"],
            scope=memory["scope"], agent_id=memory.get("agent_id") or "", memory_type=memory["memory_type"],
            level=memory.get("level", 1), title=memory.get("title") or "", content=memory["content"],
            embedding=embedded.vector,
        ).save()
        state = {"embedding": embedded.mode, "embedding_provider": embedded.provider}
        if embedded.fallback_reason:
            state["embedding_fallback_reason"] = embedded.fallback_reason
        return state

    @staticmethod
    def _neo4j(memory: dict, event_type: str):
        client = Neo4jClient()
        try:
            if event_type == "delete" or memory.get("status") != "active":
                client.run("MATCH (m:SophieMemory {memory_id:$id}) DETACH DELETE m RETURN count(m) AS removed", {"id": memory["memory_id"]})
                return
            params = {k: memory.get(k) for k in ("memory_id", "user_id", "scope", "agent_id", "memory_type", "level", "title", "revision")}
            rows = client.run("MERGE (m:SophieMemory {memory_id:$memory_id}) SET m += $props WITH m MERGE (o:MemoryOwner {owner_id:$owner}) MERGE (o)-[:OWNS]->(m) RETURN m.memory_id AS id", {"memory_id": memory["memory_id"], "props": params, "owner": memory.get("agent_id") or f'user:{memory["user_id"]}'})
            if not rows: raise RuntimeError("neo4j_write_failed")
            for token in re.findall(r"[\u4e00-\u9fff]{2,8}|[A-Za-z][\w-]{2,}", f'{memory.get("title", "")} {memory.get("content", "")[:500]}')[:12]:
                client.run("MATCH (m:SophieMemory {memory_id:$id}) MERGE (c:MemoryConcept {name:$name, user_id:$user}) MERGE (m)-[:MENTIONS]->(c) RETURN c.name AS name", {"id": memory["memory_id"], "name": token.lower(), "user": memory["user_id"]})
        finally: client.close()
