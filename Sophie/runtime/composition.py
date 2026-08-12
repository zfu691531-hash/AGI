"""The one composition root for v2 runtime collaborators.

It intentionally contains no framework or legacy imports.  AGI compatibility
adapters construct this object and keep current API/SSE contracts unchanged.
"""
from dataclasses import dataclass

from Sophie.ports import AgentResolverPort, AgentRuntimePort, CapabilityGatewayPort, ContextProviderPort, PromptResolverPort, TraceSinkPort


@dataclass(frozen=True)
class LinkedRuntime:
    agent_resolver: AgentResolverPort
    context_provider: ContextProviderPort
    prompt_resolver: PromptResolverPort
    capability_gateway: CapabilityGatewayPort
    trace_sink: TraceSinkPort
    turn_runtime: AgentRuntimePort | None = None


def compose_linked_runtime(*, agent_resolver: AgentResolverPort, context_provider: ContextProviderPort,
                           prompt_resolver: PromptResolverPort, capability_gateway: CapabilityGatewayPort,
                           trace_sink: TraceSinkPort,
                           turn_runtime: AgentRuntimePort | None = None) -> LinkedRuntime:
    """Explicit construction keeps test doubles and rollback adapters simple."""
    return LinkedRuntime(
        agent_resolver,
        context_provider,
        prompt_resolver,
        capability_gateway,
        trace_sink,
        turn_runtime,
    )
