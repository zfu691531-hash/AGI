from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from memory_platform.domain.enums import SourceType
from memory_platform.domain.models import MemoryAtom, RecallResult


class PolicyOverride(BaseModel):
    mode: str = "auto"
    token_budget: int = 1800
    time_window_days: int | None = None
    min_confidence: float = 0.2


class ExtractMemoryRequest(BaseModel):
    tenant_id: str = "personal"
    user_id: str = "me"
    scene: str = "generic_assistant"
    source_type: SourceType = SourceType.USER_DIALOGUE
    source_event_id: str = Field(default_factory=lambda: str(uuid4()))
    content: str
    occurred_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    trace_id: str = Field(default_factory=lambda: str(uuid4()))
    write: bool = True


class NodeWriteResult(BaseModel):
    node_id: str
    memory_id: str | None = None
    subject_type: str = "user"
    subject_id: str = ""
    scope: str = "private"
    layer: str
    function: str = "fact"
    operation: str
    content: str | None = None
    confidence: float
    activation: float = 0.0
    version: int = 1
    status: str = "active"
    evidence_refs: list[str] = Field(default_factory=list)
    trace_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ExtractMemoryResponse(BaseModel):
    event_id: str
    idempotent: bool = False
    atoms: list[MemoryAtom]
    nodes: list[NodeWriteResult]
    events: list[str]
    trace_id: str


class RecallMemoryRequest(BaseModel):
    tenant_id: str = "personal"
    user_id: str = "me"
    scene: str = "generic_assistant"
    query: str
    trace_id: str = Field(default_factory=lambda: str(uuid4()))
    context: dict[str, Any] = Field(default_factory=dict)
    policy: PolicyOverride = Field(default_factory=PolicyOverride)


class FeedbackRequest(BaseModel):
    tenant_id: str = "personal"
    user_id: str = "me"
    scene: str = "generic_assistant"
    target_id: str
    accepted: bool | None = None
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    comment: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    trace_id: str = Field(default_factory=lambda: str(uuid4()))


class FeedbackResponse(BaseModel):
    feedback_id: str
    l1_recorded: bool
    memory_write_status: str = "succeeded"
    generated_memory: ExtractMemoryResponse | None = None


class ReflectRequest(BaseModel):
    tenant_id: str = "personal"
    user_id: str = "me"
    scene: str = "generic_assistant"
    time_window_days: int = 30
    write: bool = False
    trace_id: str = Field(default_factory=lambda: str(uuid4()))


class ReflectResponse(BaseModel):
    candidates: list[dict[str, Any]]
    written: list[NodeWriteResult] = Field(default_factory=list)
    trace_id: str


class MemoryGovernanceRequest(BaseModel):
    action: Literal["approve", "publish", "reject", "escalate", "freeze", "rollback"]
    operator_id: str = "operator:memory-governance"
    comment: str = ""
    published_scope: str = "shared_category"
    trace_id: str = Field(default_factory=lambda: str(uuid4()))


class MemoryGovernanceResponse(BaseModel):
    memory_id: str
    action: str
    status: str
    scope: str
    review_status: str
    memory_status: str
    evidence_count: int
    contradiction_count: int
    governance_event: dict[str, Any]
    node: NodeWriteResult


class MemoryLifecycleRequest(BaseModel):
    action: Literal[
        "merge",
        "correction",
        "correct",
        "contradict",
        "counter-evidence",
        "counter_evidence",
        "freeze",
        "unfreeze",
        "delete",
        "soft_delete",
        "restore",
        "decay",
        "promote",
        "demote",
    ]
    operator_id: str = "operator:memory-lifecycle"
    comment: str = ""
    content: str | None = None
    evidence_content: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence_delta: float | None = Field(default=None, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)
    trace_id: str = Field(default_factory=lambda: str(uuid4()))


class MemoryLifecycleResponse(BaseModel):
    memory_id: str
    action: str
    status: str
    version: int
    confidence: float
    audit_event: dict[str, Any]
    node: NodeWriteResult


class WorkingMemoryWriteRequest(BaseModel):
    tenant_id: str = "personal"
    user_id: str = "me"
    scene: str = "generic_assistant"
    content: str
    ttl_seconds: int = Field(default=600, ge=1, le=86400)
    metadata: dict[str, Any] = Field(default_factory=dict)
    trace_id: str = Field(default_factory=lambda: str(uuid4()))


class WorkingMemoryEntryResponse(BaseModel):
    entry_id: str
    tenant_id: str
    user_id: str
    scene: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    expires_at: datetime
    remaining_ttl_seconds: int


class ChatRequest(BaseModel):
    tenant_id: str = "personal"
    user_id: str = "me"
    scene: str = "generic_assistant"
    session_id: str = Field(default_factory=lambda: str(uuid4()))
    message: str
    context: dict[str, Any] = Field(default_factory=dict)
    policy: PolicyOverride = Field(default_factory=PolicyOverride)
    trace_id: str = Field(default_factory=lambda: str(uuid4()))


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    trace_id: str
    memory_context: RecallResult
    extraction: ExtractMemoryResponse
