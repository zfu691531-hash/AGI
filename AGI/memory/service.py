from __future__ import annotations

import json
import hashlib
import re
import uuid
from collections import defaultdict

from AGI.memory.coordination import AuthoritativeMemoryWriter, DreamSuggestionClaims
from AGI.memory.indexing import MemoryIndexCoordinator
from AGI.memory.neural_runtime import NeuralMemoryRuntime
from AGI.memory.recall_runtime import AnchoredRecallRuntime, RetrievalHit, SynapseEdge, SynapseExpander
from AGI.memory.safety import MemorySafetyViolation, enforce_memory_payload, inspect_memory_payload
from AGI.memory.schemas import MemoryCreate, MemoryProposal, MemoryRecord, MemoryUpdate
from AGI.models.db.cognitive_memory import (
    AGICognitiveMemory, AGIMemoryDreamRun, AGIMemoryForgetReceipt,
    AGIMemoryGrantRow, AGIMemoryNeuralEvent, AGIMemoryOutbox,
    AGIMemoryProposalRow, AGIMemoryRevision, AGIMemorySessionScope,
    AGIMemorySynapse,
)
from AGI.models.db.message import AGIMessage
from AGI.models.vdb.cognitive_memory_vector import AGICognitiveMemoryVector
from Base.Client.neo4jClient import Neo4jClient

class CognitiveMemoryService:
    def __init__(self, indexer: MemoryIndexCoordinator | None = None, neural: NeuralMemoryRuntime | None = None,
                 recall_runtime: AnchoredRecallRuntime | None = None, embedding_provider=None,
                 writer: AuthoritativeMemoryWriter | None = None):
        self.indexer = indexer or MemoryIndexCoordinator(embedding_provider=embedding_provider); self.neural = neural or NeuralMemoryRuntime()
        self.recall_runtime = recall_runtime or AnchoredRecallRuntime()
        self.writer = writer

    @staticmethod
    def _record(row, index_state=None) -> MemoryRecord:
        data = row.model_dump()
        for key in ("created_at", "updated_at"):
            if data.get(key) is not None: data[key] = str(data[key])
        data.pop("id", None); data["title"] = data.get("title") or ""; data["index_state"] = index_state or {}
        return MemoryRecord(**data)

    @staticmethod
    def validate_scope(scope: str, agent_id: str | None):
        if scope == "agent_private" and not agent_id: raise ValueError("agent_id_required")
        if scope == "sophie_global" and agent_id: raise ValueError("global_memory_cannot_have_agent")

    def create(self, user_id: str, request: MemoryCreate, *, neural_signals: dict | None = None) -> MemoryRecord:
        return self._create(user_id, request, neural_signals=neural_signals)

    def _create(self, user_id: str, request: MemoryCreate, *, neural_signals: dict | None = None,
                memory_id: str | None = None) -> MemoryRecord:
        self.validate_scope(request.scope, request.agent_id)
        request = request.model_copy(update=enforce_memory_payload({
            "title": request.title, "content": request.content,
        }))
        memory_id = memory_id or uuid.uuid4().hex
        writer = self.writer or AuthoritativeMemoryWriter()
        mutation = writer.create({"memory_id": memory_id, "user_id": user_id, **request.model_dump(), "revision": 1})
        row = AGICognitiveMemory.find_one_by(user_id=user_id, memory_id=memory_id)
        if not row: raise RuntimeError("memory_missing_after_commit")
        record = self._record(row)
        outbox = writer.outbox(mutation.event_id)
        self.indexer.process(outbox)
        states = outbox.model_dump()
        neural_state = self.neural.encode(record, neural_signals)
        embedding_state = self.indexer.index_state(memory_id)
        return record.model_copy(update={"index_state": {"milvus": states["milvus_status"], "neo4j": states["neo4j_status"], "neural": neural_state["consolidation_state"], **embedding_state}})

    def get(self, user_id: str, memory_id: str) -> MemoryRecord | None:
        row = AGICognitiveMemory.find_one_by(user_id=user_id, memory_id=memory_id)
        return self._record(row) if row else None

    def list(self, user_id: str, agent_id: str | None = None, status: str = "active", limit: int = 100) -> list[MemoryRecord]:
        filters = {"user_id": user_id, "status": status}
        if agent_id: filters["agent_id"] = agent_id
        scope = "agent_private" if agent_id else "sophie_global"; filters["scope"] = scope
        return [self._record(row) for row in AGICognitiveMemory.find_by(limit=limit, order_by="updated_at", order="DESC", **filters)]

    def bootstrap_defaults(self, user_id: str, agent_id: str | None = None) -> list[MemoryRecord]:
        """Create an editable onboarding memory set once for an empty scope."""
        existing = self.list(user_id, agent_id, limit=100)
        if existing: return existing
        owner = f"专项 Agent {agent_id}" if agent_id else "Sophie"
        templates = (
            ("working", 0, "示例 · 此刻关注什么", f"{owner} 的工作记忆保存当前对话目标和临时上下文；任务结束后，这些内容可以淡出或被更重要的信息替代。"),
            ("episodic", 1, "示例 · 第一次打开记忆图谱", "我打开了认知记忆图谱，并通过海马体查看带有时间、人物和事件线索的经历。"),
            ("semantic", 2, "示例 · 记忆系统如何工作", "MySQL 保存可审计的正式记忆，Milvus 负责语义相似度召回，Neo4j 负责概念关系和深层联想。"),
            ("preference", 2, "示例 · 模型主动管理记忆", f"{owner} 会在每轮对话后主动识别稳定偏好、事实与经验；高置信度内容自动整理，敏感信息不会进入记忆。"),
            ("procedural", 3, "示例 · 主动召回与整理", "高价值核心记忆常驻上下文，其余归档记忆按需召回；模型会主动去重、写入或修订，并把动作写入 Trace。"),
            ("dream", 3, "示例 · 梦境整理原则", "梦境整理会寻找重复经历、稳定模式和可抽取概念，只生成聚合与分层建议；人工审核通过前不会改写正式记忆。"),
        )
        scope = "agent_private" if agent_id else "sophie_global"
        for memory_type, level, title, content in templates:
            self.create(user_id, MemoryCreate(
                scope=scope, agent_id=agent_id, level=level, memory_type=memory_type,
                title=title, content=content, importance=.25, confidence=.35,
                source_message_id=f"system:memory-onboarding:{memory_type}",
            ))
        return self.list(user_id, agent_id, limit=100)

    def update(self, user_id: str, memory_id: str, request: MemoryUpdate, *, neural_signals: dict | None = None) -> MemoryRecord:
        row = AGICognitiveMemory.find_one_by(user_id=user_id, memory_id=memory_id)
        if not row or row.status == "deleted": raise KeyError(memory_id)
        changes = request.model_dump(exclude_none=True)
        text_changes = {key: changes[key] for key in ("title", "content") if key in changes}
        if text_changes:
            changes.update(enforce_memory_payload(text_changes))
        writer = self.writer or AuthoritativeMemoryWriter()
        current = self._record(row).model_dump(exclude={"index_state"})
        mutation = writer.update(current, changes)
        row = AGICognitiveMemory.find_one_by(user_id=user_id, memory_id=memory_id)
        if not row: raise RuntimeError("memory_missing_after_commit")
        record = self._record(row)
        outbox = writer.outbox(mutation.event_id)
        self.indexer.process(outbox)
        states = outbox.model_dump()
        neural_state = self.neural.encode(record, neural_signals)
        return record.model_copy(update={"index_state": {
            "milvus": states["milvus_status"], "neo4j": states["neo4j_status"],
            "neural": neural_state["consolidation_state"],
            **self.indexer.index_state(memory_id),
        }})

    def delete(self, user_id: str, memory_id: str) -> bool:
        """Soft-delete a memory while retaining revisions and audit history."""
        row = AGICognitiveMemory.find_one_by(user_id=user_id, memory_id=memory_id)
        if not row: return False
        writer = self.writer or AuthoritativeMemoryWriter()
        current = self._record(row).model_dump(exclude={"index_state"})
        mutation = writer.update(
            current, {"status": "deleted", "content": "[deleted]", "title": "已删除"},
            reason="soft_deleted",
        )
        self.indexer.process(writer.outbox(mutation.event_id))
        self.neural.forget(user_id, row.agent_id, memory_id)
        return True

    @staticmethod
    def _delete_rows(model, **filters) -> int:
        count = 0
        for item in model.find_by(limit=10000, **filters):
            if not item.delete():
                raise RuntimeError(f"hard_forget_{model.table_alias}_delete_failed")
            count += 1
        return count

    @staticmethod
    def _scrub_dream_summary(summary: dict, memory_id: str) -> tuple[dict, bool]:
        """Remove suggestions and ID references derived from a forgotten memory."""
        changed = False
        suggestions = []
        for suggestion in summary.get("suggestions", []):
            sources = suggestion.get("source_memory_ids", [])
            if memory_id in sources or suggestion.get("created_memory_id") == memory_id:
                changed = True
                continue
            suggestions.append(suggestion)
        if suggestions != summary.get("suggestions", []):
            summary["suggestions"] = suggestions

        def scrub(value, key: str = ""):
            nonlocal changed
            if isinstance(value, dict):
                return {name: scrub(item, name) for name, item in value.items()}
            if isinstance(value, list):
                if key.endswith("memory_ids") or key in {"memory_ids", "corticalized_memory_ids"}:
                    filtered = [item for item in value if item != memory_id]
                    changed = changed or filtered != value
                    return filtered
                return [scrub(item, key) for item in value]
            return value

        return scrub(summary), changed

    def hard_forget(self, user_id: str, memory_id: str) -> dict:
        """Irreversibly erase a memory and all content-bearing derivatives.

        External indexes are synchronously removed before the authoritative row.
        If either index cannot be confirmed deleted, the operation fails closed
        and the SQL source remains available for a safe retry.
        """
        row = AGICognitiveMemory.find_one_by(user_id=user_id, memory_id=memory_id)
        if not row:
            raise KeyError(memory_id)

        index_states = self.indexer.hard_delete(memory_id, user_id)
        cleanup = {"milvus": index_states["milvus"], "neo4j": index_states["neo4j"]}

        # Neural cleanup creates a content-free operational event; erase every
        # event referencing this ID below so the forget receipt is the sole audit.
        neural_cleanup = self.neural.forget(user_id, row.agent_id, memory_id)
        if neural_cleanup:
            cleanup.update(neural_cleanup)
        cleanup["revisions"] = self._delete_rows(AGIMemoryRevision, memory_id=memory_id)
        cleanup["proposals"] = self._delete_rows(AGIMemoryProposalRow, user_id=user_id, confirmed_memory_id=memory_id)
        cleanup["outbox"] = self._delete_rows(AGIMemoryOutbox, memory_id=memory_id)

        dream_updates = 0
        for dream in AGIMemoryDreamRun.find_by(user_id=user_id, limit=10000):
            summary, changed = self._scrub_dream_summary(json.loads(dream.summary_json or "{}"), memory_id)
            if changed:
                if not dream.update(summary_json=json.dumps(summary, ensure_ascii=False)):
                    raise RuntimeError("hard_forget_dream_scrub_failed")
                dream_updates += 1
        cleanup["dream_runs_scrubbed"] = dream_updates

        neural_events = 0
        for event in AGIMemoryNeuralEvent.find_by(user_id=user_id, limit=10000):
            try:
                referenced = memory_id in json.loads(event.memory_ids_json or "[]")
            except (TypeError, ValueError):
                referenced = memory_id in (event.memory_ids_json or "")
            if referenced:
                if not event.delete():
                    raise RuntimeError("hard_forget_neural_event_delete_failed")
                neural_events += 1
        cleanup["neural_events"] = neural_events
        cleanup["record"] = 1 if row.delete() else 0
        if cleanup["record"] != 1:
            raise RuntimeError("hard_forget_record_delete_failed")

        receipt = AGIMemoryForgetReceipt(
            receipt_id=uuid.uuid4().hex,
            user_id=user_id,
            memory_id_hash=hashlib.sha256(memory_id.encode()).hexdigest(),
            scope=row.scope,
            agent_id=row.agent_id,
            cleanup_json=json.dumps(cleanup, ensure_ascii=False, sort_keys=True),
        )
        if receipt.save() < 0:
            raise RuntimeError("hard_forget_receipt_write_failed")
        return {
            "forgotten": True,
            "mode": "hard",
            "receipt_id": receipt.receipt_id,
            "memory_id_hash": receipt.memory_id_hash,
            "cleanup": cleanup,
        }

    def bind_session(self, user_id: str, session_uuid: str, agent_id: str | None):
        row = AGIMemorySessionScope.find_one_by(session_uuid=session_uuid)
        if row and (row.user_id != user_id or row.agent_id != agent_id): raise ValueError("session_agent_scope_conflict")
        if not row: AGIMemorySessionScope(session_uuid=session_uuid, user_id=user_id, agent_id=agent_id).save()

    def set_grant(self, user_id: str, agent_id: str, category: str, enabled: bool):
        row = AGIMemoryGrantRow.find_one_by(user_id=user_id, agent_id=agent_id, category=category)
        if row: row.update(enabled=1 if enabled else 0, revision=row.revision + 1)
        else: AGIMemoryGrantRow(user_id=user_id, agent_id=agent_id, category=category, enabled=1 if enabled else 0).save()
        if not enabled:
            revoked_ids = {
                memory.memory_id for memory in AGICognitiveMemory.find_by(
                    user_id=user_id, scope="sophie_global", memory_type=category,
                    status="active", limit=10000,
                )
            }
            if revoked_ids:
                for synapse in AGIMemorySynapse.find_by(user_id=user_id, agent_id=agent_id, limit=10000):
                    if synapse.source_memory_id in revoked_ids or synapse.target_memory_id in revoked_ids:
                        synapse.delete()

    def grants(self, user_id: str, agent_id: str) -> tuple[str, ...]:
        return tuple(row.category for row in AGIMemoryGrantRow.find_by(user_id=user_id, agent_id=agent_id, enabled=1, limit=100))

    def authorized_memories(self, user_id: str, agent_id: str | None) -> dict[str, MemoryRecord]:
        """Return the authoritative, currently granted memory set for a run scope."""
        items = self.list(user_id, agent_id, limit=10000)
        if agent_id:
            categories = set(self.grants(user_id, agent_id))
            if categories:
                items += [
                    item for item in self.list(user_id, None, limit=10000)
                    if item.memory_type in categories
                ]
        return {item.memory_id: item for item in items if item.status == "active"}

    def feedback(
        self, user_id: str, agent_id: str | None, memory_ids: list[str], *,
        outcome: str, session_uuid: str | None = None,
        evidence_pairs: list[dict] | None = None, reward: float | None = None,
    ) -> dict:
        """Authorization-gated facade over delayed neural feedback.

        Callers may submit only IDs recovered from a server-owned answer Trace;
        this boundary rechecks current SQL grants so revoked or stale Trace IDs
        cannot mutate an Engram or synapse.
        """
        authorized = self.authorized_memories(user_id, agent_id)
        requested = list(dict.fromkeys(str(item) for item in memory_ids if item))
        permitted = [item for item in requested if item in authorized]
        permitted_set = set(permitted)
        pairs = []
        for pair in evidence_pairs or []:
            source, target = str(pair.get("source") or ""), str(pair.get("target") or "")
            if source in permitted_set and target in permitted_set and source != target:
                pairs.append({**pair, "source": source, "target": target})
        result = self.neural.feedback(
            user_id, agent_id, permitted, outcome=outcome,
            session_uuid=session_uuid, reward=reward,
            evidence_pairs=pairs,
            permission_filter=lambda memory_id: memory_id in permitted_set,
        )
        return {
            **result,
            "authorized_count": len(permitted),
            "rejected_count": len(requested) - len(permitted),
            "attribution_pair_count": len(pairs),
        }

    def answer_feedback(self, user_id: str, message_uuid: str, outcome: str) -> dict:
        """Evaluate one persisted assistant answer without trusting client IDs."""
        message = AGIMessage.find_one_by(
            user_id=user_id, message_uuid=message_uuid, role="assistant",
        )
        if not message:
            raise KeyError(message_uuid)
        try:
            runtime = json.loads(message.metadata_json or "{}")
        except (TypeError, ValueError):
            runtime = {}
        if not isinstance(runtime, dict):
            runtime = {}

        previous = runtime.get("memory_feedback")
        if isinstance(previous, dict):
            if previous.get("outcome") != outcome:
                raise ValueError("answer_feedback_already_recorded")
            return {**previous, "idempotent": True, "changed": False}

        agent_id = runtime.get("agent_id") or None
        saved_scope = AGIMemorySessionScope.find_one_by(
            user_id=user_id, session_uuid=message.session_uuid,
        )
        if saved_scope and saved_scope.agent_id != agent_id:
            raise ValueError("answer_feedback_scope_mismatch")

        memory_trace = runtime.get("memory") if isinstance(runtime.get("memory"), dict) else {}
        # accepted_memory_ids is produced by the anchored jury. ``recalled`` is
        # intersected as a second proof that an Engram entered this answer's prompt.
        accepted = list(dict.fromkeys(
            str(item) for item in memory_trace.get("accepted_memory_ids", []) if item
        ))
        recalled = {
            str(item.get("memory_id")) for item in memory_trace.get("recalled", [])
            if isinstance(item, dict) and item.get("used_in_prompt") and item.get("memory_id")
        }
        trace_ids = [item for item in accepted if item in recalled]
        pairs = [
            dict(pair) for pair in memory_trace.get("attribution_pairs", [])
            if isinstance(pair, dict)
            and pair.get("source_kind") in {"graph", "synapse"}
            and pair.get("source") in trace_ids and pair.get("target") in trace_ids
        ]
        feedback = self.feedback(
            user_id, agent_id, trace_ids, outcome=outcome,
            session_uuid=message.session_uuid, evidence_pairs=pairs,
            reward=.8 if outcome == "success" else 0,
        )
        summary = {
            "outcome": outcome,
            "idempotent": False,
            "changed": bool(feedback["memory_ids"] or feedback["synapses_changed"]),
            "trace": {
                "message_uuid": message_uuid,
                "agent_id": agent_id,
                "accepted_trace_count": len(trace_ids),
                "authorized_count": feedback["authorized_count"],
                "rejected_count": feedback["rejected_count"],
                "attribution_pair_count": feedback["attribution_pair_count"],
                "synapses_changed": feedback["synapses_changed"],
                "changes": feedback["changes"],
            },
        }
        runtime["memory_feedback"] = summary
        if not message.update(metadata_json=json.dumps(runtime, ensure_ascii=False)):
            raise RuntimeError("answer_feedback_persist_failed")
        return summary

    def propose(
        self, user_id: str, agent_id: str | None, content: str,
        source_message_id: str | None = None, *, title: str = "",
        memory_type: str = "episodic", level: int = 1, confidence: float = .75,
    ) -> MemoryProposal | None:
        if not content.strip(): return None
        try:
            safe = enforce_memory_payload({
                "title": title.strip() or content.strip()[:80],
                "content": content.strip(),
            })
        except MemorySafetyViolation:
            return None
        # A post-answer retry (or a legacy compatibility caller) must not make
        # a second pending proposal for the same source turn and scope.  Keep
        # confirmation as the sole write authority.
        if source_message_id:
            existing = AGIMemoryProposalRow.find_by(
                user_id=user_id, source_message_id=source_message_id, limit=20,
                order_by="created_at", order="DESC",
            )
            for row in existing:
                if row.agent_id == agent_id and row.status in {"pending", "confirmed"}:
                    return MemoryProposal(**{
                        **row.model_dump(exclude={"id", "decided_at"}),
                        "created_at": str(row.created_at) if row.created_at else None,
                    })
        proposal = MemoryProposal(
            proposal_id=uuid.uuid4().hex, user_id=user_id, agent_id=agent_id,
            proposed_content=safe["content"][:12000], proposed_title=safe["title"][:255],
            proposed_type=memory_type, proposed_level=max(0, min(4, level)),
            source_message_id=source_message_id, confidence=max(0.0, min(1.0, confidence)),
        )
        AGIMemoryProposalRow(**proposal.model_dump(exclude={"created_at"})).save(); return proposal

    def autonomously_store(
        self, user_id: str, agent_id: str | None, *, title: str, content: str,
        memory_type: str, level: int, importance: float, confidence: float,
        source_message_id: str | None = None, intent: str = "store", signals: dict | None = None,
    ) -> tuple[MemoryRecord, str]:
        """Apply a model-selected, low-risk memory mutation inside the pinned scope."""
        normalized = re.sub(r"\s+", "", content).lower()
        existing = self.list(user_id, agent_id, limit=200)
        for item in existing:
            if item.memory_type == memory_type and re.sub(r"\s+", "", item.content).lower() == normalized:
                return item, "unchanged"
        if intent == "correct" and title.strip():
            same_title = next((item for item in existing if item.memory_type == memory_type and item.title.strip() == title.strip()), None)
            if same_title:
                updated = self.update(user_id, same_title.memory_id, MemoryUpdate(
                    title=title, content=content, memory_type=memory_type,
                    level=level, importance=importance,
                ), neural_signals=signals)
                return updated, "updated"
        created = self.create(user_id, MemoryCreate(
            scope="agent_private" if agent_id else "sophie_global", agent_id=agent_id,
            level=level, memory_type=memory_type, title=title, content=content,
            importance=importance, confidence=confidence, source_message_id=source_message_id,
        ), neural_signals=signals)
        return created, "created"

    def proposals(self, user_id: str, agent_id: str | None = None):
        filters = {"user_id": user_id, "status": "pending"}
        if agent_id: filters["agent_id"] = agent_id
        rows = AGIMemoryProposalRow.find_by(limit=100, order_by="created_at", order="DESC", **filters)
        if agent_id is None: rows = [row for row in rows if row.agent_id is None]
        return [MemoryProposal(**{**row.model_dump(exclude={"id", "decided_at"}), "created_at": str(row.created_at) if row.created_at else None}) for row in rows]

    def decide(self, user_id: str, proposal_id: str, accept: bool, edited_content: str | None = None):
        row = AGIMemoryProposalRow.find_one_by(user_id=user_id, proposal_id=proposal_id)
        if not row or row.status != "pending": raise KeyError(proposal_id)
        if not accept: row.update(status="rejected"); return None
        memory = self.create(user_id, MemoryCreate(scope="agent_private" if row.agent_id else "sophie_global", agent_id=row.agent_id, level=row.proposed_level, memory_type=row.proposed_type, title=row.proposed_title or "", content=edited_content or row.proposed_content, confidence=row.confidence, source_message_id=row.source_message_id))
        row.update(status="confirmed", confirmed_memory_id=memory.memory_id); return memory

    def recall(self, user_id: str, query: str, agent_id: str | None, mode: str = "quick", limit: int = 8):
        categories = self.grants(user_id, agent_id) if agent_id else ()
        considered = list(self.authorized_memories(user_id, agent_id).values())
        # SQL scope/grants are authoritative.  Every downstream index and edge
        # may only rank IDs from this freshly computed set.
        authorized = {item.memory_id: item for item in considered}
        authorized_ids = set(authorized)
        rankings: dict[str, list[RetrievalHit]] = {
            "core": [], "dense": [], "bm25": [], "temporal": [],
            "entity": [], "graph": [], "synapse": [],
        }

        results = []
        query_embedding = self.indexer.embed_text(query)
        try:
            results = AGICognitiveMemoryVector.scoped_search(
                query, query_embedding.vector, user_id, agent_id, categories, max(limit * 3, limit),
            )
        except Exception:
            # Retrieval remains available through deterministic lexical/entity
            # rankings when Milvus or an embedding provider is unavailable.
            results = []

        def payload(item: MemoryRecord, **extra) -> dict:
            return {**item.model_dump(), **extra}

        # The current Milvus adapter returns a fused dense/BM25 list.  Preserve
        # that ordering as dense evidence without pretending its raw score is
        # comparable with any other retriever; RRF only consumes ranks.
        vector_ids = [result.get("memory_id") for result in results]
        vector_records = [authorized[memory_id] for memory_id in vector_ids if memory_id in authorized]
        rankings["dense"] = [
            RetrievalHit(item.memory_id, "dense", rank, payload(item, retrieval_mode=f"{query_embedding.mode}_hybrid"))
            for rank, item in enumerate(vector_records, 1)
        ]
        # High-value memories form a small always-visible core, analogous to
        # MemGPT/Letta memory blocks. Everything else remains archival/searchable.
        core = sorted(
            (item for item in considered if item.importance >= .75 and item.level >= 2),
            key=lambda item: (item.importance, item.confidence, item.updated_at or item.created_at or ""),
            reverse=True,
        )[:4]
        rankings["core"] = [
            RetrievalHit(item.memory_id, "core", rank, payload(item))
            for rank, item in enumerate(core, 1)
        ]

        def lexical_terms(text: str) -> set[str]:
            lowered = text.lower()
            terms = set(re.findall(r"[a-z0-9_.-]{2,}", lowered))
            for run in re.findall(r"[\u4e00-\u9fff]+", lowered):
                terms.add(run)
                terms.update(run[index:index + 2] for index in range(max(0, len(run) - 1)))
            return terms

        query_terms = lexical_terms(query)
        lexical = []
        for item in considered:
            overlap = query_terms & lexical_terms(f"{item.title or ''} {item.content}")
            if overlap:
                lexical.append((len(overlap), item.importance, item))
        lexical.sort(key=lambda value: (value[0], value[1], value[2].memory_id), reverse=True)
        rankings["entity"] = [
            RetrievalHit(item.memory_id, "entity", rank, payload(item, entity_overlap=score))
            for rank, (score, _importance, item) in enumerate(lexical[:max(limit * 3, limit)], 1)
        ]

        if re.search(r"今天|昨天|前天|明天|现在|目前|曾经|之前|以后|最近|上周|上月|去年|\d{4}[年/-]", query):
            temporal = sorted(
                considered,
                key=lambda item: item.updated_at or item.created_at or "",
                reverse=True,
            )[:max(limit * 3, limit)]
            rankings["temporal"] = [
                RetrievalHit(item.memory_id, "temporal", rank, payload(item))
                for rank, item in enumerate(temporal, 1)
            ]

        seed_ids = list(dict.fromkeys(
            hit.memory_id for source in ("dense", "core", "entity", "temporal") for hit in rankings[source]
        ))[:max(limit * 4, limit)]
        graph = []
        synapse_attributions = []
        if mode == "deep" and seed_ids:
            try:
                # Both ends are constrained to the authorization set computed
                # from current SQL grants. Neo4j relationships are never an
                # authorization source, so stale edges cannot revive access.
                client = Neo4jClient(); graph = client.run(
                    "MATCH (m:SophieMemory)-[:MENTIONS]->(c)<-[:MENTIONS]-(related:SophieMemory) "
                    "WHERE m.memory_id IN $selected_ids AND m.user_id=$user "
                    "AND related.memory_id IN $authorized_ids AND related.user_id=$user "
                    "AND related.memory_id <> m.memory_id "
                    "RETURN m.memory_id AS source, c.name AS concept, related.memory_id AS related LIMIT 30",
                    {"selected_ids": seed_ids, "authorized_ids": list(authorized_ids), "user": user_id},
                ); client.close()
                selected_set, authorized_set = set(seed_ids), authorized_ids
                graph = [
                    link for link in graph
                    if link.get("source") in selected_set
                    and link.get("source") in authorized_set
                    and link.get("related") in authorized_set
                ]
                rankings["graph"] = [
                    RetrievalHit(
                        link["related"], "graph", rank,
                        payload(authorized[link["related"]], relations=[link.get("concept", "")], graph_source=link["source"]),
                    )
                    for rank, link in enumerate(graph, 1)
                ]
            except Exception:
                graph = []

            def synapse_rows(frontier):
                rows = []
                for source in frontier:
                    rows.extend(AGIMemorySynapse.find_by(
                        user_id=user_id, source_memory_id=source, limit=200,
                    ))
                return rows

            try:
                def edge_provider(frontier):
                    return [
                        SynapseEdge(
                            row.source_memory_id, row.target_memory_id, row.relation_type,
                            row.weight, row.polarity,
                            {"user_id": row.user_id, "agent_id": row.agent_id},
                        )
                        for row in synapse_rows(frontier)
                    ]

                def permitted(edge: SynapseEdge) -> bool:
                    return (
                        edge.source in authorized_ids and edge.target in authorized_ids
                        and edge.metadata.get("user_id") == user_id
                        and edge.metadata.get("agent_id") in {None, agent_id}
                    )

                expanded = SynapseExpander(edge_provider, permitted).expand(
                    seed_ids, max_hops=2, max_nodes=max(limit * 4, limit),
                )
                # Recheck current authorization after expansion as a second
                # fail-closed boundary, matching the graph Trace scrub.
                expanded = [item for item in expanded if item.memory_id in authorized_ids and item.parent_memory_id in authorized_ids]
                synapse_attributions = [{
                    "source": item.parent_memory_id, "target": item.memory_id,
                    "relation_type": str(item.relation_type).upper(),
                    "source_kind": "synapse",
                    "evidence": f"accepted synapse expansion hop {item.hop}",
                } for item in expanded]
                rankings["synapse"] = [
                    RetrievalHit(
                        item.memory_id, "synapse", rank,
                        payload(authorized[item.memory_id], relations=[item.relation_type],
                                synapse_parent=item.parent_memory_id, synapse_hop=item.hop,
                                synapse_activation=item.activation),
                    )
                    for rank, item in enumerate(expanded, 1)
                ]
            except Exception:
                rankings["synapse"] = []

        accepted, anchored_trace = self.recall_runtime.recall(query, rankings, limit=limit)
        selected = [authorized[item.memory_id] for item in accepted if item.memory_id in authorized]
        accepted_ids = {item.memory_id for item in accepted}
        attribution_pairs = []
        attribution_pairs.extend(
            pair for pair in synapse_attributions
            if pair["source"] in accepted_ids and pair["target"] in accepted_ids
        )
        for link in graph:
            if link.get("source") in accepted_ids and link.get("related") in accepted_ids:
                attribution_pairs.append({
                    "source": link["source"], "target": link["related"],
                    "relation_type": "CO_ACTIVATED", "source_kind": "graph",
                    "evidence": f"shared graph concept: {str(link.get('concept') or '')[:120]}",
                })
        unique_pairs = []
        seen_pairs = set()
        for pair in attribution_pairs:
            key = tuple(sorted((pair["source"], pair["target"]))) + (pair["relation_type"],)
            if key not in seen_pairs:
                seen_pairs.add(key); unique_pairs.append(pair)
        neural = self.neural.activate(
            user_id, agent_id, selected,
            phase="deep_recall" if mode == "deep" else "quick_recall",
        )
        rejected = [item for item in anchored_trace["candidates"] if not item["accepted"]]
        trace = {
            "mode": mode, "considered_count": len(considered),
            "embedding": {
                "mode": query_embedding.mode,
                "provider": query_embedding.provider,
                **({"fallback_reason": query_embedding.fallback_reason} if query_embedding.fallback_reason else {}),
            },
            "core_memory_ids": [item.memory_id for item in core],
            "recalled": [{
                "memory_id": item.memory_id, "revision": item.revision, "scope": item.scope,
                "type": item.memory_type, "level": item.level, "used_in_prompt": True,
                "resident": item.memory_id in {core_item.memory_id for core_item in core},
            } for item in selected],
            "graph_hops": 2 if graph else 0, "graph_links": graph,
            "granted_categories": list(categories), "neural": neural,
            **anchored_trace,
            "anchor": anchored_trace["query_anchor"],
            "rrf": anchored_trace["fusion"],
            "jury": {item["memory_id"]: item["jury_votes"] for item in anchored_trace["candidates"]},
            "rejections": rejected,
            "attribution_pairs": unique_pairs,
        }
        return selected, trace

    def dream(self, user_id: str, agent_id: str | None, limit: int = 50):
        memories = self.list(user_id, agent_id, limit=limit); groups = defaultdict(list)
        for item in memories: groups[(item.memory_type, re.sub(r"\s+", "", item.title.lower())[:20])].append(item)
        suggestions = []
        for items in groups.values():
            if len(items) > 1:
                suggestions.append({"kind": "merge", "source_memory_ids": [x.memory_id for x in items], "target_level": min(4, max(x.level for x in items) + 1), "title": items[0].title or "聚合记忆", "content": "；".join(dict.fromkeys(x.content for x in items))[:12000], "status": "pending"})
        # Dream output is derived rather than user-authored: redact unsafe spans
        # and preserve the reviewable remainder instead of persisting a secret or
        # failing the whole consolidation run.
        suggestions = inspect_memory_payload(
            {"suggestions": suggestions}, sensitive_policy="redact",
        ).sanitized["suggestions"]
        neural = self.neural.consolidate(user_id, agent_id, memories)
        run_id = uuid.uuid4().hex; summary = {"run_id": run_id, "status": "review_required", "input_count": len(memories), "suggestions": suggestions, "neural": neural}
        AGIMemoryDreamRun(run_id=run_id, user_id=user_id, agent_id=agent_id, status="review_required", summary_json=json.dumps(summary, ensure_ascii=False)).save()
        return summary

    def accept_dream(self, user_id: str, run_id: str, suggestion_index: int):
        with DreamSuggestionClaims.lock(run_id, suggestion_index):
            row = AGIMemoryDreamRun.find_one_by(user_id=user_id, run_id=run_id)
            if not row: raise KeyError(run_id)
            summary = json.loads(row.summary_json or "{}")
            suggestions = summary.get("suggestions", [])
            if suggestion_index < 0 or suggestion_index >= len(suggestions): raise ValueError("dream_suggestion_not_found")
            suggestion = suggestions[suggestion_index]
            if suggestion.get("status") == "accepted":
                memory = self.get(user_id, suggestion["created_memory_id"])
                if not memory: raise RuntimeError("accepted_dream_memory_missing")
                return {"run_id": run_id, "suggestion_index": suggestion_index, "memory": memory.model_dump()}
            if suggestion.get("status") == "accepting":
                target_id = suggestion.get("target_memory_id")
                memory = self.get(user_id, target_id) if target_id else None
                if not memory: raise RuntimeError("dream_suggestion_accept_in_progress")
                DreamSuggestionClaims.complete(summary, suggestion_index, suggestion["claim_token"], memory.memory_id)
                row.update(summary_json=json.dumps(summary, ensure_ascii=False))
                return {"run_id": run_id, "suggestion_index": suggestion_index, "memory": memory.model_dump()}

            target_id = hashlib.sha256(f"dream:{run_id}:{suggestion_index}".encode()).hexdigest()
            suggestion, claim_token = DreamSuggestionClaims.claim(
                summary, suggestion_index, target_memory_id=target_id,
            )
            if not row.update(summary_json=json.dumps(summary, ensure_ascii=False)):
                raise RuntimeError("dream_suggestion_claim_persist_failed")
            try:
                memory = self._create(user_id, MemoryCreate(
                    scope="agent_private" if row.agent_id else "sophie_global", agent_id=row.agent_id,
                    level=suggestion["target_level"], memory_type="procedural" if suggestion["target_level"] >= 4 else "semantic",
                    title=suggestion["title"], content=suggestion["content"], confidence=.8,
                ), memory_id=target_id)
                DreamSuggestionClaims.complete(summary, suggestion_index, claim_token, memory.memory_id)
                final_status = "reviewed" if all(item.get("status") not in {"pending", "accepting"} for item in suggestions) else "review_required"
                if not row.update(summary_json=json.dumps(summary, ensure_ascii=False), status=final_status):
                    raise RuntimeError("dream_suggestion_complete_persist_failed")
                return {"run_id": run_id, "suggestion_index": suggestion_index, "memory": memory.model_dump()}
            except Exception:
                # A committed deterministic target is recoverable on retry; only
                # release the claim when the authoritative write never landed.
                if not self.get(user_id, target_id):
                    DreamSuggestionClaims.release(summary, suggestion_index, claim_token)
                    row.update(summary_json=json.dumps(summary, ensure_ascii=False))
                raise

    def reject_dream(self, user_id: str, run_id: str, suggestion_index: int):
        row = AGIMemoryDreamRun.find_one_by(user_id=user_id, run_id=run_id)
        if not row: raise KeyError(run_id)
        summary = json.loads(row.summary_json or "{}")
        suggestions = summary.get("suggestions", [])
        if suggestion_index < 0 or suggestion_index >= len(suggestions): raise ValueError("dream_suggestion_not_found")
        suggestion = suggestions[suggestion_index]
        if suggestion.get("status") != "pending": raise ValueError("dream_suggestion_already_decided")
        suggestion["status"] = "rejected"
        row.update(summary_json=json.dumps(summary, ensure_ascii=False), status="reviewed" if all(item.get("status") != "pending" for item in suggestions) else "review_required")
        return {"run_id": run_id, "suggestion_index": suggestion_index, "rejected": True}

    def okf_bundle(self, user_id: str, agent_id: str | None):
        memories = self.list(user_id, agent_id, limit=1000); entries = []
        for item in memories:
            path = f"{item.memory_type}/{item.memory_id}.md"
            body = f"---\ntype: {item.memory_type}\ntitle: {json.dumps(item.title, ensure_ascii=False)}\ntimestamp: {item.updated_at or item.created_at}\ntags: [{item.memory_type}, L{item.level}]\nx-sophie-memory-id: {item.memory_id}\nx-sophie-revision: {item.revision}\nx-sophie-scope: {item.scope}\nx-sophie-agent-id: {item.agent_id or ''}\nx-sophie-review-status: confirmed\n---\n\n# {item.title or item.memory_type}\n\n{item.content}\n"
            entries.append({"path": path, "content": body})
        index = "---\ntitle: Sophie Memory Bundle\nversion: 0.1.0\nentries:\n" + "".join(f"  - {entry['path']}\n" for entry in entries) + "---\n\n# Sophie Memory Bundle\n"
        return {"format": "OKF 0.1", "scope": agent_id or "sophie-global", "index": index, "entries": entries}
