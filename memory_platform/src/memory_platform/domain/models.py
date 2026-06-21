from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from memory_platform.domain.content_refs import content_excerpt
from memory_platform.domain.enums import (
    LogicalPolarity,
    MemoryLayer,
    MemoryModality,
    MemoryStatus,
    SourceType,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def merge_content_newest_first(existing: str, new_content: str, limit: int = 500) -> str:
    excerpt = content_excerpt(new_content, limit)
    if not excerpt:
        return content_excerpt(existing, limit)
    lines = [line for line in [excerpt, *str(existing or "").splitlines()] if line]
    unique_lines = list(dict.fromkeys(lines))
    return content_excerpt("\n".join(unique_lines), limit)


class EntityMention(BaseModel):
    name: str
    type: str = "keyword"
    role: str = "mentioned"


class EmotionSpectrum(BaseModel):
    valence: str = Field(default="neutral", pattern="^(positive|neutral|negative)$")
    arousal: str = Field(default="calm", pattern="^(calm|medium|excited|angry)$")


class RawMemoryEvent(BaseModel):
    tenant_id: str = "personal"
    user_id: str = "me"
    scene: str = "generic_assistant"
    source_event_id: str = Field(default_factory=lambda: str(uuid4()))
    source_type: SourceType = SourceType.USER_DIALOGUE
    content: str
    occurred_at: datetime | None = None
    recorded_at: datetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)
    trace_id: str = Field(default_factory=lambda: str(uuid4()))


class MemoryAtom(BaseModel):
    model_config = ConfigDict(use_enum_values=False)

    atom_id: str = Field(default_factory=lambda: str(uuid4()))
    tenant_id: str
    user_id: str
    scene: str
    source_event_id: str
    content: str
    occurred_at: datetime | None = None
    recorded_at: datetime = Field(default_factory=utc_now)
    source_type: SourceType = SourceType.USER_DIALOGUE
    modalities: list[MemoryModality] = Field(default_factory=list)
    logical_polarity: LogicalPolarity = LogicalPolarity.ASSERT
    emotion: EmotionSpectrum | None = None
    psychological_tags: list[str] = Field(default_factory=list)
    entities: list[EntityMention] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    suggested_layer: MemoryLayer | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Evidence(BaseModel):
    atom_id: str
    source_event_id: str
    content: str
    confidence: float = Field(ge=0.0, le=1.0)
    polarity: LogicalPolarity = LogicalPolarity.ASSERT
    recorded_at: datetime = Field(default_factory=utc_now)
    trace_id: str | None = None
    object_uri: str | None = None
    content_hash: str | None = None
    content_excerpt: str | None = None


class MemoryNode(BaseModel):
    model_config = ConfigDict(use_enum_values=False)

    node_id: str = Field(default_factory=lambda: str(uuid4()))
    tenant_id: str
    user_id: str
    subject_type: str = "user"
    subject_id: str = ""
    scope: str = "private"
    scene: str
    layer: MemoryLayer
    function: str = "fact"
    node_type: str = "memory"
    title: str
    content: str
    summary: str | None = None
    status: MemoryStatus = MemoryStatus.ACTIVE
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    activation: float = Field(default=0.5, ge=0.0, le=1.0)
    normalized_key: str
    evidence: list[Evidence] = Field(default_factory=list)
    version: int = 1
    valid_from: datetime = Field(default_factory=utc_now)
    valid_to: datetime | None = None
    ttl_seconds: int | None = None
    updated_at: datetime = Field(default_factory=utc_now)
    trace_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def merge_atom(self, atom: MemoryAtom, new_confidence: float) -> None:
        self.confidence = new_confidence
        self.activation = min(1.0, self.activation + 0.08 + atom.importance * 0.08)
        self.version += 1
        self.updated_at = utc_now()
        excerpt = content_excerpt(atom.content)
        if excerpt and excerpt not in self.content:
            self.content = merge_content_newest_first(self.content, excerpt)
            self.summary = content_excerpt(self.content, 160)
        self.evidence.append(
            Evidence(
                atom_id=atom.atom_id,
                source_event_id=atom.source_event_id,
                content=excerpt,
                confidence=atom.confidence,
                polarity=atom.logical_polarity,
                trace_id=atom.metadata.get("trace_id"),
                content_excerpt=excerpt,
            )
        )

    def contradict(self, atom: MemoryAtom, new_confidence: float) -> None:
        self.confidence = new_confidence
        self.status = MemoryStatus.CONTRADICTED if new_confidence < 0.35 else self.status
        self.activation = min(1.0, self.activation + 0.05)
        self.version += 1
        self.updated_at = utc_now()
        excerpt = content_excerpt(atom.content)
        self.evidence.append(
            Evidence(
                atom_id=atom.atom_id,
                source_event_id=atom.source_event_id,
                content=excerpt,
                confidence=atom.confidence,
                polarity=LogicalPolarity.DENY,
                trace_id=atom.metadata.get("trace_id"),
                content_excerpt=excerpt,
            )
        )


class RecallPolicy(BaseModel):
    scene: str = "generic_assistant"
    mode: str = "auto"
    token_budget: int = 1800
    bucket_budgets: dict[str, int] = Field(default_factory=dict)
    min_confidence: float = 0.2
    include_layers: list[MemoryLayer] = Field(default_factory=list)
    time_window_days: int | None = None
    allow_vector: bool = True
    allow_graph: bool = True
    allow_hot_state: bool = True
    safety_first: bool = True


class RecallItem(BaseModel):
    node_id: str
    memory_id: str | None = None
    tenant_id: str
    subject_type: str = "user"
    subject_id: str = ""
    scope: str = "private"
    scene: str
    layer: MemoryLayer
    function: str = "fact"
    title: str
    content: str
    status: str = "active"
    confidence: float
    activation: float = 0.0
    score: float
    source: list[str] = Field(default_factory=list)
    reason: str = ""
    why_recalled: str = ""
    evidence_refs: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    evidence_details: list[dict[str, Any]] = Field(default_factory=list)
    impact: dict[str, Any] = Field(default_factory=dict)
    risk_notes: list[str] = Field(default_factory=list)
    trace_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RecallResult(BaseModel):
    trace_id: str | None = None
    status: str = "live"
    mode: str
    context_text: str
    items: list[RecallItem]
    groups: dict[str, list[RecallItem]] = Field(default_factory=dict)
    priority_order: list[str] = Field(default_factory=list)
    safety_items: list[RecallItem] = Field(default_factory=list)
    risk_notes: list[str] = Field(default_factory=list)
    usage: dict[str, int] = Field(default_factory=dict)
    fallback_used: bool = False
    mock: bool = False


class Feedback(BaseModel):
    feedback_id: str = Field(default_factory=lambda: str(uuid4()))
    tenant_id: str
    user_id: str
    scene: str
    target_id: str
    accepted: bool | None = None
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    comment: str | None = None
    action: str = "record"
    created_at: datetime = Field(default_factory=utc_now)
    trace_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Governance(BaseModel):
    governance_id: str = Field(default_factory=lambda: str(uuid4()))
    memory_id: str
    action: str
    operator_id: str
    review_status: str
    memory_status: str
    evidence_refs: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    trace_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Lifecycle(BaseModel):
    audit_event_id: str = Field(default_factory=lambda: str(uuid4()))
    memory_id: str
    action: str
    operator_id: str
    version_before: int
    version_after: int
    confidence_before: float
    confidence_after: float
    evidence_refs: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    trace_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


RawEvent = RawMemoryEvent
