"""Ports for the linked runtime. Implementations live in compatibility adapters."""
from __future__ import annotations

from typing import Protocol, runtime_checkable

from Sophie.contracts import AgentRuntimeRequest, CapabilityPlan, ContextPack, PromptBundle, ResolvedExecutionPlan, RunEvent, TraceV2


@runtime_checkable
class AgentResolverPort(Protocol):
    def resolve(self, request: AgentRuntimeRequest) -> ResolvedExecutionPlan: ...


@runtime_checkable
class ContextProviderPort(Protocol):
    def collect(self, request: AgentRuntimeRequest, plan: ResolvedExecutionPlan) -> ContextPack: ...


@runtime_checkable
class PromptResolverPort(Protocol):
    def compose(self, request: AgentRuntimeRequest, plan: ResolvedExecutionPlan, context: ContextPack) -> PromptBundle: ...


@runtime_checkable
class CapabilityGatewayPort(Protocol):
    def execute(self, request: AgentRuntimeRequest, plan: CapabilityPlan) -> RunEvent: ...


@runtime_checkable
class TraceSinkPort(Protocol):
    def record(self, trace: TraceV2) -> None: ...
