import json

import httpx
import pytest

from Sophie.contracts import (
    AgentRuntimeRequest,
    RuntimeConversationMessage,
    RuntimeInvocation,
)
from Sophie.ports import AgentRuntimePort
from Sophie.runtime.hermes import (
    HermesRuntimeAdapter,
    HermesRuntimeConfig,
    HermesRuntimeConfigurationError,
    HermesRuntimeError,
    create_hermes_runtime_from_environment,
)


def _config(**changes):
    values = {
        "mode": "shadow",
        "base_url": "http://127.0.0.1:8642",
        "api_key": "local-test-key",
        "model": "hermes-agent",
        "timeout_seconds": 5,
    }
    values.update(changes)
    return HermesRuntimeConfig(**values)


def test_hermes_config_is_disabled_by_default_and_never_exposes_its_key():
    assert create_hermes_runtime_from_environment({}) is None

    config = _config(api_key="do-not-print-me")

    assert "do-not-print-me" not in repr(config)


@pytest.mark.parametrize(
    "changes,code",
    [
        ({"base_url": "https://example.com"}, "hermes_runtime_must_be_loopback"),
        ({"base_url": "http://user:pass@127.0.0.1:8642"}, "invalid_hermes_runtime_url"),
        ({"api_key": ""}, "hermes_runtime_api_key_required"),
        ({"mode": "other"}, "invalid_hermes_runtime_mode"),
    ],
)
def test_hermes_config_rejects_unsafe_or_incomplete_configuration(changes, code):
    with pytest.raises(HermesRuntimeConfigurationError, match=code):
        _config(**changes)


def test_hermes_adapter_probes_required_runtime_capabilities():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        assert request.headers["authorization"] == "Bearer local-test-key"
        if request.url.path == "/v1/toolsets":
            return httpx.Response(
                200,
                json={"data": [{"name": "computer_use", "enabled": True, "tools": ["computer_use"]}]},
            )
        return httpx.Response(
            200,
            json={
                "features": {
                    "run_submission": True,
                    "run_events_sse": True,
                    "run_stop": True,
                    "run_approval_response": True,
                    "session_resources": True,
                }
            },
        )

    client = httpx.Client(base_url="http://127.0.0.1:8642", transport=httpx.MockTransport(handler))
    adapter = HermesRuntimeAdapter(_config(), client=client)

    capabilities = adapter.inspect()

    assert capabilities.status == "ready"
    assert capabilities.streaming is True
    assert capabilities.cancellation is True
    assert capabilities.approval is True
    assert capabilities.session_continuity is True
    assert capabilities.desktop_control is True
    assert isinstance(adapter, AgentRuntimePort)


def test_hermes_adapter_streams_sophie_events_without_leaking_vendor_payloads():
    observed_body = {}
    stream = "".join(
        [
            'data: {"event":"message.delta","delta":"hello "}\n\n',
            'data: {"event":"tool.started","tool_name":"web_search","args":{"token":"private"}}\n\n',
            'data: {"event":"approval.request","command":"curl -H Authorization=secret"}\n\n',
            'data: {"event":"vendor.internal","secret":"never-forward"}\n\n',
            'data: {"event":"run.completed","output":"done","usage":{"total_tokens":9}}\n\n',
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/toolsets":
            return httpx.Response(200, json={"object": "list", "data": []})
        if request.method == "POST" and request.url.path == "/v1/runs":
            observed_body.update(json.loads(request.content))
            assert request.headers["authorization"] == "Bearer local-test-key"
            return httpx.Response(202, json={"run_id": "run_12345"})
        if request.url.path == "/v1/runs/run_12345/events":
            return httpx.Response(200, text=stream, headers={"Content-Type": "text/event-stream"})
        raise AssertionError(f"unexpected request: {request.method} {request.url.path}")

    client = httpx.Client(base_url="http://127.0.0.1:8642", transport=httpx.MockTransport(handler))
    adapter = HermesRuntimeAdapter(_config(), client=client)
    invocation = RuntimeInvocation(
        request=AgentRuntimeRequest(
            request_id="request-1",
            user_id="user-1",
            session_id="session-1",
            message="do the work",
        ),
        instructions="stay safe",
        conversation_history=(RuntimeConversationMessage(role="assistant", content="prior"),),
    )

    events = list(adapter.stream(invocation))

    assert observed_body == {
        "input": "do the work",
        "session_id": "session-1",
        "model": "hermes-agent",
        "instructions": "stay safe",
        "conversation_history": [{"role": "assistant", "content": "prior"}],
    }
    assert [event.event for event in events] == [
        "run.started",
        "message.delta",
        "tool.started",
        "approval.request",
        "runtime.progress",
        "run.completed",
    ]
    assert events[1].data["content"] == "hello "
    assert events[2].data["tool_name"] == "web_search"
    assert "args" not in events[2].data
    assert "[REDACTED]" in events[3].data["summary"]
    assert events[4].data["source_event"] == "vendor.internal"
    assert "never-forward" not in str(events)


def test_hermes_adapter_recovers_terminal_state_when_event_stream_closes_early():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/toolsets":
            return httpx.Response(200, json=[])
        if request.method == "POST":
            return httpx.Response(202, json={"run_id": "run_early"})
        if request.url.path.endswith("/events"):
            return httpx.Response(200, text=": stream closed\n\n", headers={"Content-Type": "text/event-stream"})
        return httpx.Response(200, json={"status": "completed", "output": "recovered", "usage": {}})

    client = httpx.Client(base_url="http://127.0.0.1:8642", transport=httpx.MockTransport(handler))
    adapter = HermesRuntimeAdapter(_config(), client=client)
    invocation = RuntimeInvocation(
        request=AgentRuntimeRequest(request_id="r", user_id="u", session_id="s", message="hello")
    )

    events = list(adapter.stream(invocation))

    assert events[-1].event == "run.completed"
    assert events[-1].data["output"] == "recovered"


def test_hermes_adapter_exposes_only_safe_desktop_action_metadata_for_learning():
    event = HermesRuntimeAdapter._decode_event(
        json.dumps({
            "event": "tool.started",
            "tool_name": "computer_use",
            "args": {
                "action": "type_text",
                "app": "微信",
                "text": "private message",
                "token": "private-token",
                "x": 100,
                "y": 200,
            },
        }),
        "run_safe",
        "request-safe",
    )

    assert event is not None
    assert event.data["desktop_action"] == "type_text"
    assert event.data["app"] == "微信"
    assert "args" not in event.data
    assert "private message" not in str(event.data)
    assert "private-token" not in str(event.data)
    assert "x" not in event.data
    assert "y" not in event.data


def test_hermes_adapter_maps_sophie_approval_and_stop_to_runs_api():
    observed = []

    def handler(request: httpx.Request) -> httpx.Response:
        observed.append((request.url.path, json.loads(request.content) if request.content else None))
        return httpx.Response(200, json={"status": "ok"})

    client = httpx.Client(base_url="http://127.0.0.1:8642", transport=httpx.MockTransport(handler))
    adapter = HermesRuntimeAdapter(_config(mode="primary"), client=client)

    approved = adapter.approve("run_12345", True)
    stopping = adapter.stop("run_12345")

    assert observed == [
        ("/v1/runs/run_12345/approval", {"choice": "once"}),
        ("/v1/runs/run_12345/stop", None),
    ]
    assert approved.data["approved"] is True
    assert stopping.event == "run.stopping"
    assert adapter._stop_requested.is_set()


def test_interrupt_event_stream_closes_owned_loopback_client():
    adapter = HermesRuntimeAdapter(_config(mode="supervised"))

    adapter.interrupt_event_stream()

    assert adapter._stop_requested.is_set()
    assert adapter._client.is_closed


def test_shadow_mode_fails_closed_when_hermes_has_executable_tools():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/toolsets"
        return httpx.Response(
            200,
            json={"data": [{"name": "core", "enabled": True, "tools": ["write_file"]}]},
        )

    client = httpx.Client(base_url="http://127.0.0.1:8642", transport=httpx.MockTransport(handler))
    adapter = HermesRuntimeAdapter(_config(), client=client)
    invocation = RuntimeInvocation(
        request=AgentRuntimeRequest(request_id="r", user_id="u", session_id="s", message="hello")
    )

    with pytest.raises(HermesRuntimeError, match="hermes_shadow_tools_enabled"):
        list(adapter.stream(invocation))


def test_supervised_mode_allows_only_the_computer_use_toolset():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/toolsets":
            return httpx.Response(
                200,
                json={"data": [{"name": "computer_use", "enabled": True, "tools": ["computer_use"]}]},
            )
        if request.method == "POST" and request.url.path == "/v1/runs":
            return httpx.Response(202, json={"run_id": "run_supervised"})
        if request.url.path.endswith("/events"):
            return httpx.Response(
                200,
                text='data: {"event":"run.completed","output":"observed"}\n\n',
                headers={"Content-Type": "text/event-stream"},
            )
        raise AssertionError(f"unexpected request: {request.method} {request.url.path}")

    client = httpx.Client(base_url="http://127.0.0.1:8642", transport=httpx.MockTransport(handler))
    adapter = HermesRuntimeAdapter(_config(mode="supervised"), client=client)
    invocation = RuntimeInvocation(
        request=AgentRuntimeRequest(request_id="r", user_id="u", session_id="s", message="look")
    )

    assert list(adapter.stream(invocation))[-1].event == "run.completed"


def test_supervised_mode_rejects_any_additional_toolset():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/toolsets"
        return httpx.Response(
            200,
            json={
                "data": [
                    {"name": "computer_use", "enabled": True, "tools": ["computer_use"]},
                    {"name": "terminal", "enabled": True, "tools": ["terminal"]},
                ]
            },
        )

    client = httpx.Client(base_url="http://127.0.0.1:8642", transport=httpx.MockTransport(handler))
    adapter = HermesRuntimeAdapter(_config(mode="supervised"), client=client)
    invocation = RuntimeInvocation(
        request=AgentRuntimeRequest(request_id="r", user_id="u", session_id="s", message="look")
    )

    with pytest.raises(HermesRuntimeError, match="hermes_supervised_toolset_policy_failed"):
        list(adapter.stream(invocation))


def test_disabled_adapter_refuses_to_execute():
    adapter = HermesRuntimeAdapter(HermesRuntimeConfig())
    invocation = RuntimeInvocation(
        request=AgentRuntimeRequest(request_id="r", user_id="u", session_id="s", message="hello")
    )

    with pytest.raises(HermesRuntimeError, match="hermes_runtime_disabled"):
        list(adapter.stream(invocation))
