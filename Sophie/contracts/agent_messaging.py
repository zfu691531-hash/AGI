"""Versioned contracts for local, mobile, and federated Agent messaging.

These models deliberately describe Sophie domain messages rather than the wire
types of MCP, A2A, HTTP, or a specific message broker. Protocol adapters convert
at the boundary so the product model can evolve independently.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


AGENT_MESSAGING_PROTOCOL_VERSION = "sophie.agent-messaging/v1"
_IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:@/-]*$"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class _ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AgentAddress(_ContractModel):
    """Logical Agent identity, independent of its current network endpoint."""

    owner_id: str = Field(min_length=1, max_length=128, pattern=_IDENTIFIER_PATTERN)
    agent_id: str = Field(min_length=1, max_length=128, pattern=_IDENTIFIER_PATTERN)
    device_id: str | None = Field(default=None, min_length=1, max_length=128, pattern=_IDENTIFIER_PATTERN)


class CapabilityTransport(str, Enum):
    LOCAL = "local"
    MCP = "mcp"
    A2A = "a2a"
    HTTP = "http"


class AgentCapability(_ContractModel):
    """A versioned capability declaration published by an Agent."""

    capability_uri: str = Field(min_length=3, max_length=512)
    version: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    transport: CapabilityTransport
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    risk_level: Literal["low", "medium", "high"] = "low"
    requires_confirmation: bool = False


class AgentManifest(_ContractModel):
    """Discoverable Agent profile; runtime endpoints live in adapters."""

    address: AgentAddress
    display_name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    revision: int = Field(default=1, ge=1)
    capabilities: tuple[AgentCapability, ...] = ()
    labels: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def capability_uris_are_unique(self) -> "AgentManifest":
        keys = [(item.capability_uri, item.version) for item in self.capabilities]
        if len(keys) != len(set(keys)):
            raise ValueError("capability URI and version pairs must be unique")
        return self


class AgentMessageKind(str, Enum):
    TEXT = "text"
    EVENT = "event"
    TASK = "task"
    CAPABILITY_REQUEST = "capability_request"
    CAPABILITY_RESULT = "capability_result"


class ArtifactReference(_ContractModel):
    """Reference to content kept outside the message envelope."""

    artifact_id: str = Field(min_length=1, max_length=128, pattern=_IDENTIFIER_PATTERN)
    name: str = Field(min_length=1, max_length=255)
    media_type: str = Field(min_length=1, max_length=255)
    uri: str = Field(min_length=1, max_length=2000)
    sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")
    size_bytes: int | None = Field(default=None, ge=0)


class AgentEnvelope(_ContractModel):
    """Canonical message passed between Sophie messaging modules."""

    protocol_version: Literal["sophie.agent-messaging/v1"] = AGENT_MESSAGING_PROTOCOL_VERSION
    message_id: str = Field(default_factory=lambda: uuid4().hex, min_length=1, max_length=128)
    conversation_id: str = Field(min_length=1, max_length=128, pattern=_IDENTIFIER_PATTERN)
    sender: AgentAddress
    recipients: tuple[AgentAddress, ...] = Field(min_length=1, max_length=64)
    kind: AgentMessageKind
    created_at: datetime = Field(default_factory=_utc_now)
    expires_at: datetime | None = None
    correlation_id: str | None = Field(default=None, min_length=1, max_length=128)
    causation_id: str | None = Field(default=None, min_length=1, max_length=128)
    reply_to: str | None = Field(default=None, min_length=1, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=256)
    capability: AgentCapability | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    artifacts: tuple[ArtifactReference, ...] = ()

    @field_validator("created_at", "expires_at")
    @classmethod
    def timestamps_must_include_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("timestamps must include a timezone")
        return value

    @model_validator(mode="after")
    def validate_envelope(self) -> "AgentEnvelope":
        if self.expires_at is not None and self.expires_at <= self.created_at:
            raise ValueError("expires_at must be later than created_at")
        recipient_keys = [
            (item.owner_id, item.agent_id, item.device_id)
            for item in self.recipients
        ]
        if len(recipient_keys) != len(set(recipient_keys)):
            raise ValueError("recipients must be unique")
        capability_kinds = {
            AgentMessageKind.CAPABILITY_REQUEST,
            AgentMessageKind.CAPABILITY_RESULT,
        }
        if self.kind in capability_kinds and self.capability is None:
            raise ValueError("capability messages require a capability descriptor")
        return self


class DeliveryStatus(str, Enum):
    ACCEPTED = "accepted"
    DELIVERED = "delivered"
    REJECTED = "rejected"
    EXPIRED = "expired"


class DeliveryReceipt(_ContractModel):
    message_id: str = Field(min_length=1, max_length=128)
    recipient: AgentAddress
    status: DeliveryStatus
    received_at: datetime = Field(default_factory=_utc_now)
    detail: str | None = Field(default=None, max_length=1000)

    @field_validator("received_at")
    @classmethod
    def received_at_must_include_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("received_at must include a timezone")
        return value
