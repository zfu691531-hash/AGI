"""Infrastructure-independent ports for Agent discovery and delivery."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from Sophie.contracts.agent_messaging import (
    AgentAddress,
    AgentEnvelope,
    AgentManifest,
    DeliveryReceipt,
)


@runtime_checkable
class AgentDirectoryPort(Protocol):
    def get(self, address: AgentAddress) -> AgentManifest | None:
        """Resolve the latest known manifest for an Agent."""


@runtime_checkable
class AgentTransportPort(Protocol):
    def deliver(self, envelope: AgentEnvelope) -> tuple[DeliveryReceipt, ...]:
        """Deliver one canonical envelope without exposing wire details."""
