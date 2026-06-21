from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from memory_platform.domain.content_refs import content_excerpt
from memory_platform.domain.enums import (
    LogicalPolarity,
    MemoryLayer,
    MemoryModality,
    MemoryStatus,
    SourceType,
    coerce_memory_layer,
)
from memory_platform.domain.models import (
    EmotionSpectrum,
    EntityMention,
    Evidence,
    MemoryAtom,
    MemoryNode,
    RawMemoryEvent,
)
from memory_platform.infrastructure.database import (
    AtomRecord,
    ChatMessageRecord,
    FeedbackRecord,
    NodeRecord,
    RawEventRecord,
)


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    return json.loads(value)


def enum_value(value) -> str:
    return value.value if hasattr(value, "value") else str(value)


def expand_layer_values(layers: list[str]) -> list[str]:
    values = set(layers)
    if MemoryLayer.FACT.value in values:
        values.add("W")
    if "W" in values:
        values.add(MemoryLayer.FACT.value)
    if MemoryLayer.PREDICTION.value in values:
        values.add("M")
    if "M" in values:
        values.add(MemoryLayer.PREDICTION.value)
    return list(values)


class SqlAlchemyMemoryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

    def save_raw_event(self, event: RawMemoryEvent) -> None:
        record = RawEventRecord(
            id=str(uuid4()),
            tenant_id=event.tenant_id,
            user_id=event.user_id,
            scene=event.scene,
            source_event_id=event.source_event_id,
            source_type=enum_value(event.source_type),
            content=content_excerpt(event.content),
            occurred_at=event.occurred_at,
            recorded_at=event.recorded_at,
            metadata_json=dumps(event.metadata),
            trace_id=event.trace_id,
        )
        self.session.add(record)
        self.session.flush()

    def raw_event_exists(self, tenant_id: str, user_id: str, source_event_id: str) -> bool:
        stmt = select(RawEventRecord).where(
            RawEventRecord.tenant_id == tenant_id,
            RawEventRecord.user_id == user_id,
            RawEventRecord.source_event_id == source_event_id,
        )
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def list_atoms_by_source(
        self, tenant_id: str, user_id: str, source_event_id: str
    ) -> list[tuple[MemoryAtom, str]]:
        stmt = select(AtomRecord).where(
            AtomRecord.tenant_id == tenant_id,
            AtomRecord.user_id == user_id,
            AtomRecord.source_event_id == source_event_id,
        )
        return [(self._atom_from_record(record), record.node_id) for record in self.session.execute(stmt).scalars()]

    def save_atom(self, atom: MemoryAtom, node_id: str) -> None:
        record = AtomRecord(
            atom_id=atom.atom_id,
            node_id=node_id,
            tenant_id=atom.tenant_id,
            user_id=atom.user_id,
            scene=atom.scene,
            source_event_id=atom.source_event_id,
            content=content_excerpt(atom.content),
            occurred_at=atom.occurred_at,
            recorded_at=atom.recorded_at,
            source_type=enum_value(atom.source_type),
            modalities_json=dumps([enum_value(item) for item in atom.modalities]),
            logical_polarity=enum_value(atom.logical_polarity),
            emotion_json=dumps(atom.emotion.model_dump(mode="json")) if atom.emotion else None,
            psychological_tags_json=dumps(atom.psychological_tags),
            entities_json=dumps([entity.model_dump() for entity in atom.entities]),
            confidence=atom.confidence,
            importance=atom.importance,
            suggested_layer=enum_value(atom.suggested_layer) if atom.suggested_layer else None,
            metadata_json=dumps(atom.metadata),
        )
        self.session.add(record)
        self.session.flush()

    def find_node_by_key(
        self,
        tenant_id: str,
        user_id: str,
        scene: str,
        layer: str,
        normalized_key: str,
        *,
        subject_type: str | None = None,
        subject_id: str | None = None,
        scope: str | None = None,
        function: str | None = None,
    ) -> MemoryNode | None:
        base_stmt = select(NodeRecord).where(
            NodeRecord.tenant_id == tenant_id,
            NodeRecord.user_id == user_id,
            NodeRecord.scene == scene,
            NodeRecord.layer == layer,
            NodeRecord.normalized_key == normalized_key,
        )
        stmt = base_stmt
        if subject_type is not None:
            stmt = stmt.where(NodeRecord.subject_type == subject_type)
        if subject_id is not None:
            stmt = stmt.where(NodeRecord.subject_id == subject_id)
        if scope is not None:
            stmt = stmt.where(NodeRecord.scope == scope)
        if function is not None:
            stmt = stmt.where(NodeRecord.function == function)
        record = self.session.execute(stmt).scalar_one_or_none()
        if record is None and any(value is not None for value in (subject_type, subject_id, scope, function)):
            record = self.session.execute(base_stmt).scalars().first()
        return self._node_from_record(record) if record else None

    def save_node(self, node: MemoryNode) -> None:
        existing = self.session.get(NodeRecord, node.node_id)
        if existing is None:
            existing = NodeRecord(node_id=node.node_id)
            self.session.add(existing)
        node.metadata = {
            **node.metadata,
            "tenant_id": node.tenant_id,
            "subject_type": node.subject_type,
            "subject_id": node.subject_id,
            "scope": node.scope,
            "scene": node.scene,
            "layer": enum_value(node.layer),
            "function": node.function,
            "memory_function": node.function,
            "trace_id": node.trace_id,
        }
        existing.tenant_id = node.tenant_id
        existing.user_id = node.user_id
        existing.subject_type = node.subject_type
        existing.subject_id = node.subject_id
        existing.scope = node.scope
        existing.scene = node.scene
        existing.layer = enum_value(node.layer)
        existing.function = node.function
        existing.node_type = node.node_type
        existing.title = node.title
        existing.content = content_excerpt(node.content)
        existing.summary = content_excerpt(node.summary, 160) if node.summary else None
        existing.status = enum_value(node.status)
        existing.confidence = node.confidence
        existing.activation = node.activation
        existing.normalized_key = node.normalized_key
        evidence = []
        for item in node.evidence:
            dumped = item.model_dump(mode="json")
            dumped["content"] = content_excerpt(dumped.get("content", ""))
            dumped["content_excerpt"] = dumped.get("content_excerpt") or dumped["content"]
            evidence.append(dumped)
        existing.evidence_json = dumps(evidence)
        existing.version = node.version
        existing.valid_from = node.valid_from
        existing.valid_to = node.valid_to
        existing.ttl_seconds = node.ttl_seconds
        existing.updated_at = node.updated_at
        existing.trace_id = node.trace_id
        existing.metadata_json = dumps(node.metadata)
        self.session.flush()

    def get_node(self, node_id: str) -> MemoryNode | None:
        record = self.session.get(NodeRecord, node_id)
        return self._node_from_record(record) if record else None

    def list_nodes(
        self,
        tenant_id: str,
        user_id: str,
        scene: str | None = None,
        layers: list[str] | None = None,
        min_confidence: float = 0.0,
        include_inactive: bool = False,
        limit: int = 200,
    ) -> list[MemoryNode]:
        stmt = select(NodeRecord).where(
            NodeRecord.tenant_id == tenant_id,
            NodeRecord.user_id == user_id,
            NodeRecord.confidence >= min_confidence,
        )
        if scene:
            stmt = stmt.where(NodeRecord.scene == scene)
        if layers:
            stmt = stmt.where(NodeRecord.layer.in_(expand_layer_values(layers)))
        if not include_inactive:
            stmt = stmt.where(NodeRecord.status.in_(["active", "candidate", "contradicted", "frozen"]))
        stmt = stmt.order_by(NodeRecord.updated_at.desc()).limit(limit)
        return [self._node_from_record(record) for record in self.session.execute(stmt).scalars()]

    def list_nodes_for_recall(
        self,
        tenant_id: str,
        user_id: str,
        scene: str | None = None,
        layers: list[str] | None = None,
        min_confidence: float = 0.0,
        include_shared_scopes: list[str] | None = None,
        limit: int = 300,
    ) -> list[MemoryNode]:
        stmt = select(NodeRecord).where(
            NodeRecord.tenant_id == tenant_id,
            NodeRecord.confidence >= min_confidence,
            NodeRecord.status.in_(["active", "candidate", "contradicted", "frozen"]),
        )
        if scene:
            stmt = stmt.where(NodeRecord.scene == scene)
        if layers:
            stmt = stmt.where(NodeRecord.layer.in_(expand_layer_values(layers)))
        shared_scopes = set(include_shared_scopes or [])
        if shared_scopes:
            stmt = stmt.where(or_(NodeRecord.user_id == user_id, NodeRecord.scope.in_(shared_scopes)))
        else:
            stmt = stmt.where(or_(NodeRecord.user_id == user_id, NodeRecord.subject_type == "shared"))
        stmt = stmt.order_by(NodeRecord.updated_at.desc()).limit(limit)
        return [self._node_from_record(record) for record in self.session.execute(stmt).scalars()]

    def list_all_nodes(self, limit: int = 1000) -> list[MemoryNode]:
        stmt = select(NodeRecord).order_by(NodeRecord.updated_at.desc()).limit(limit)
        return [self._node_from_record(record) for record in self.session.execute(stmt).scalars()]

    def list_nodes_for_reflection(
        self,
        tenant_id: str,
        scene: str,
        min_confidence: float = 0.0,
        include_inactive: bool = True,
        limit: int = 1000,
    ) -> list[MemoryNode]:
        stmt = select(NodeRecord).where(
            NodeRecord.tenant_id == tenant_id,
            NodeRecord.scene == scene,
            NodeRecord.confidence >= min_confidence,
        )
        if not include_inactive:
            stmt = stmt.where(NodeRecord.status.in_(["active", "candidate", "contradicted", "frozen"]))
        stmt = stmt.order_by(NodeRecord.updated_at.desc()).limit(limit)
        return [self._node_from_record(record) for record in self.session.execute(stmt).scalars()]

    def search_nodes_like(
        self,
        tenant_id: str,
        user_id: str,
        scene: str,
        query: str,
        layers: list[str] | None = None,
        min_confidence: float = 0.0,
        limit: int = 50,
    ) -> list[MemoryNode]:
        terms = [term for term in query.replace("，", " ").replace("。", " ").split() if term]
        stmt = select(NodeRecord).where(
            NodeRecord.tenant_id == tenant_id,
            NodeRecord.user_id == user_id,
            NodeRecord.scene == scene,
            NodeRecord.confidence >= min_confidence,
        )
        if layers:
            stmt = stmt.where(NodeRecord.layer.in_(expand_layer_values(layers)))
        if terms:
            stmt = stmt.where(
                or_(
                    *[NodeRecord.content.like(f"%{term}%") for term in terms],
                    *[NodeRecord.title.like(f"%{term}%") for term in terms],
                )
            )
        stmt = stmt.order_by(NodeRecord.updated_at.desc()).limit(limit)
        return [self._node_from_record(record) for record in self.session.execute(stmt).scalars()]

    def record_chat_message(
        self,
        tenant_id: str,
        user_id: str,
        session_id: str,
        scene: str,
        role: str,
        content: str,
        trace_id: str,
        memory_context: dict | None = None,
        message_id: str | None = None,
    ) -> str:
        message_id = message_id or str(uuid4())
        self.session.add(
            ChatMessageRecord(
                message_id=message_id,
                tenant_id=tenant_id,
                user_id=user_id,
                session_id=session_id,
                scene=scene,
                role=role,
                content=content_excerpt(content),
                created_at=datetime.now(timezone.utc),
                trace_id=trace_id,
                memory_context_json=dumps(memory_context or {}),
            )
        )
        self.session.flush()
        return message_id

    def list_recent_messages(
        self, tenant_id: str, user_id: str, session_id: str, limit: int = 8
    ) -> list[dict]:
        stmt = (
            select(ChatMessageRecord)
            .where(
                ChatMessageRecord.tenant_id == tenant_id,
                ChatMessageRecord.user_id == user_id,
                ChatMessageRecord.session_id == session_id,
            )
            .order_by(ChatMessageRecord.created_at.desc())
            .limit(limit)
        )
        rows = list(self.session.execute(stmt).scalars())
        rows.reverse()
        return [
            {
                "message_id": row.message_id,
                "role": row.role,
                "content": row.content,
                "created_at": row.created_at.isoformat(),
                "trace_id": row.trace_id,
            }
            for row in rows
        ]

    def save_feedback(
        self,
        tenant_id: str,
        user_id: str,
        scene: str,
        target_id: str,
        accepted: bool | None,
        score: float | None,
        comment: str | None,
        trace_id: str,
        metadata: dict | None = None,
        feedback_id: str | None = None,
    ) -> str:
        feedback_id = feedback_id or str(uuid4())
        self.session.add(
            FeedbackRecord(
                feedback_id=feedback_id,
                tenant_id=tenant_id,
                user_id=user_id,
                scene=scene,
                target_id=target_id,
                accepted=None if accepted is None else int(accepted),
                score=score,
                comment=content_excerpt(comment) if comment is not None else None,
                created_at=datetime.now(timezone.utc),
                trace_id=trace_id,
                metadata_json=dumps(metadata or {}),
            )
        )
        self.session.flush()
        return feedback_id

    def _atom_from_record(self, record: AtomRecord) -> MemoryAtom:
        return MemoryAtom(
            atom_id=record.atom_id,
            tenant_id=record.tenant_id,
            user_id=record.user_id,
            scene=record.scene,
            source_event_id=record.source_event_id,
            content=record.content,
            occurred_at=record.occurred_at,
            recorded_at=record.recorded_at,
            source_type=SourceType(record.source_type),
            modalities=[MemoryModality(item) for item in loads(record.modalities_json, [])],
            logical_polarity=LogicalPolarity(record.logical_polarity),
            emotion=EmotionSpectrum(**loads(record.emotion_json, {})) if record.emotion_json else None,
            psychological_tags=loads(record.psychological_tags_json, []),
            entities=[EntityMention(**item) for item in loads(record.entities_json, [])],
            confidence=record.confidence,
            importance=record.importance,
            suggested_layer=coerce_memory_layer(record.suggested_layer) if record.suggested_layer else None,
            metadata=loads(record.metadata_json, {}),
        )

    def _node_from_record(self, record: NodeRecord) -> MemoryNode:
        metadata = loads(record.metadata_json, {})
        record_scope = getattr(record, "scope", None)
        subject_type = str(
            metadata.get("subject_type")
            or getattr(record, "subject_type", None)
            or ("shared" if str(record_scope or metadata.get("scope", "")).startswith("shared") else "user")
        )
        subject_id = str(
            metadata.get("subject_id")
            or getattr(record, "subject_id", None)
            or (record.user_id.split(":", 1)[1] if ":" in record.user_id else record.user_id)
        )
        scope = str(metadata.get("scope") or record_scope or "private")
        function = str(metadata.get("function") or metadata.get("memory_function") or getattr(record, "function", None) or "fact")
        return MemoryNode(
            node_id=record.node_id,
            tenant_id=record.tenant_id,
            user_id=record.user_id,
            subject_type=subject_type,
            subject_id=subject_id,
            scope=scope,
            scene=record.scene,
            layer=coerce_memory_layer(record.layer),
            function=function,
            node_type=record.node_type,
            title=record.title,
            content=record.content,
            summary=record.summary,
            status=MemoryStatus(record.status),
            confidence=record.confidence,
            activation=record.activation,
            normalized_key=record.normalized_key,
            evidence=[Evidence(**item) for item in loads(record.evidence_json, [])],
            version=record.version,
            valid_from=record.valid_from,
            valid_to=record.valid_to,
            ttl_seconds=record.ttl_seconds,
            updated_at=record.updated_at,
            trace_id=getattr(record, "trace_id", None) or metadata.get("trace_id"),
            metadata=metadata,
        )
