from datetime import datetime

import pytest

from Sophie.contracts import (
    AgentRuntimeRequest, CapabilityPlan, ContextItem, ContextPack,
    PromptBundle, PromptSegment, ResolvedExecutionPlan, RunEvent,
    RuntimeCapabilities, RuntimeConversationMessage, RuntimeInvocation,
    TraceV2, VersionRef,
)


def test_runtime_contracts_pin_versions_and_keep_runtime_grants_traceable():
    request = AgentRuntimeRequest(request_id="r1", user_id="u1", session_id="s1", message="hello")
    prompt = VersionRef(component_id="chat", version_id="chat:v2")
    plan = ResolvedExecutionPlan(
        request_id=request.request_id, requested_agent_id="project", resolved_agent_id="project",
        agent_version_id="project:v4", prompt_versions=(prompt,), resolution_source="user_selected",
    )
    pack = ContextPack(items=(ContextItem(item_id="m1", kind="memory", content="private", provenance="memory:m1"),), grant_snapshot={"shared_memory": True})
    trace = TraceV2(run_id="run1", request_id="r1", plan=plan, context=(pack.items[0].trace_dict(),), events=(RunEvent(event="resolved"),))
    assert trace.plan.agent_version_id == "project:v4"
    assert trace.context[0]["provenance"] == "memory:m1"
    assert pack.requires_local_model is True


def test_runtime_contracts_reject_unpinned_agent_and_unknown_fields():
    with pytest.raises(ValueError, match="supplied together"):
        ResolvedExecutionPlan(request_id="r", resolved_agent_id="a", resolution_source="user_selected")
    with pytest.raises(ValueError):
        AgentRuntimeRequest(request_id="r", user_id="u", session_id="s", message="x", unsafe=True)


def test_locked_prompt_and_capability_confirmation_contract():
    bundle = PromptBundle(segments=(PromptSegment(segment_id="safety", stage="safety", content="locked", locked=True),))
    capability = CapabilityPlan(capability_id="writer", version=VersionRef(component_id="writer", version_id="writer:v1"), operation="write", confirmation_required=True, configuration_digest="a" * 64)
    assert bundle.segments[0].locked is True
    assert capability.confirmation_required is True


def test_runtime_invocation_and_capabilities_are_vendor_independent():
    request = AgentRuntimeRequest(request_id="r", user_id="u", session_id="s", message="next")
    invocation = RuntimeInvocation(
        request=request,
        instructions="safe",
        conversation_history=(RuntimeConversationMessage(role="assistant", content="prior"),),
    )
    capabilities = RuntimeCapabilities(
        runtime_id="alternate-runtime",
        available=True,
        streaming=True,
        cancellation=True,
        approval=True,
        status="ready",
    )

    assert invocation.conversation_history[0].content == "prior"
    assert capabilities.runtime_id == "alternate-runtime"
