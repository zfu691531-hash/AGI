"""Infrastructure-free contracts for the linked Sophie runtime.

These models describe the v2 seam only.  Compatibility adapters own conversion
to legacy HTTP/SSE/database shapes, so importing this module cannot initialise
storage, providers, or a web framework.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


RUNTIME_CONTRACT_VERSION = "sophie-runtime/v2"


class RuntimeContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    contract_version: Literal["sophie-runtime/v2"] = RUNTIME_CONTRACT_VERSION


class VersionRef(RuntimeContract):
    component_id: str = Field(min_length=1, max_length=160)
    version_id: str = Field(min_length=1, max_length=160)


class AgentRuntimeRequest(RuntimeContract):
    request_id: str = Field(min_length=1, max_length=160)
    user_id: str = Field(min_length=1, max_length=160)
    session_id: str = Field(min_length=1, max_length=160)
    message: str = Field(min_length=1, max_length=100_000)
    requested_agent_id: str | None = None
    input_type: str = "text"
    requested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RuntimeConversationMessage(RuntimeContract):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=100_000)


class RuntimeInvocation(RuntimeContract):
    """One transport-independent turn handed to a replaceable Agent runtime."""

    request: AgentRuntimeRequest
    instructions: str | None = Field(default=None, max_length=100_000)
    conversation_history: tuple[RuntimeConversationMessage, ...] = ()
    model: str | None = Field(default=None, min_length=1, max_length=160)


class RuntimeCapabilities(RuntimeContract):
    runtime_id: str = Field(min_length=1, max_length=120)
    available: bool = False
    streaming: bool = False
    cancellation: bool = False
    approval: bool = False
    session_continuity: bool = False
    desktop_control: bool = False
    status: Literal["ready", "degraded", "unavailable"] = "unavailable"


class ResolvedExecutionPlan(RuntimeContract):
    request_id: str
    requested_agent_id: str | None = None
    resolved_agent_id: str | None = None
    agent_version_id: str | None = None
    prompt_versions: tuple[VersionRef, ...] = ()
    skill_versions: tuple[VersionRef, ...] = ()
    tool_versions: tuple[VersionRef, ...] = ()
    mcp_versions: tuple[VersionRef, ...] = ()
    resolution_source: Literal["user_selected", "user_instruction", "sophie_default", "agent_suggestion"]
    session_pinned: bool = True

    @model_validator(mode="after")
    def _versioned_agent_is_complete(self) -> "ResolvedExecutionPlan":
        if (self.resolved_agent_id is None) != (self.agent_version_id is None):
            raise ValueError("resolved_agent_id and agent_version_id must be supplied together")
        return self


class ContextItem(RuntimeContract):
    item_id: str = Field(min_length=1, max_length=200)
    kind: Literal["memory", "knowledge", "tool_result"]
    content: str = Field(min_length=1)
    provenance: str = Field(min_length=1, max_length=300)
    score: float = 0.0
    private: bool = True
    cloud_allowed: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

    def trace_dict(self) -> dict[str, Any]:
        return {"item_id": self.item_id, "kind": self.kind, "provenance": self.provenance[:160], "score": round(self.score, 4)}


class ContextPack(RuntimeContract):
    items: tuple[ContextItem, ...] = ()
    char_budget: int = Field(default=8000, ge=1, le=200_000)
    grant_snapshot: dict[str, bool] = Field(default_factory=dict)

    @property
    def requires_local_model(self) -> bool:
        return any(not item.cloud_allowed for item in self.items)


class PromptSegment(RuntimeContract):
    segment_id: str = Field(min_length=1, max_length=160)
    stage: Literal["safety", "agent", "system", "skill", "preference", "context", "capability", "user"]
    content: str
    locked: bool = False
    version: VersionRef | None = None


class PromptBundle(RuntimeContract):
    segments: tuple[PromptSegment, ...]
    format_schema: dict[str, Any] = Field(default_factory=dict)


class CapabilityPlan(RuntimeContract):
    capability_id: str = Field(min_length=1, max_length=160)
    version: VersionRef
    parameters: dict[str, Any] = Field(default_factory=dict)
    operation: Literal["read", "write"] = "read"
    confirmation_required: bool = False
    configuration_digest: str = Field(min_length=16, max_length=128)
    timeout_seconds: int = Field(default=30, ge=1, le=600)


class RunEvent(RuntimeContract):
    event: str = Field(min_length=1, max_length=100)
    at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    data: dict[str, Any] = Field(default_factory=dict)


class TraceV2(RuntimeContract):
    run_id: str = Field(min_length=1, max_length=160)
    request_id: str = Field(min_length=1, max_length=160)
    plan: ResolvedExecutionPlan
    context: tuple[dict[str, Any], ...] = ()
    capabilities: tuple[dict[str, Any], ...] = ()
    events: tuple[RunEvent, ...] = ()
    route: str | None = None
    duration_ms: int | None = Field(default=None, ge=0)
