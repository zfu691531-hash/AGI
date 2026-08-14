import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.dependencies import get_current_user_id
from AGI.services.desktop_fast_path import FastDesktopCommand, FastDesktopResult
from Sophie.api.router import router
from Sophie.contracts import RunEvent, RuntimeCapabilities


class FakeRuntime:
    runtime_id = "hermes-agent"

    def __init__(self, mode="supervised"):
        self.config = SimpleNamespace(mode=mode)
        self.closed = False
        self.invocation = None
        self.approvals = []
        self.stops = []
        self.interrupted = False

    def inspect(self):
        return RuntimeCapabilities(runtime_id=self.runtime_id, available=True, status="ready")

    def stream(self, invocation):
        self.invocation = invocation
        yield RunEvent(event="run.started", data={"run_id": "run_12345"})
        yield RunEvent(event="approval.request", data={"run_id": "run_12345", "summary": "click"})

    def approve(self, run_id, approved):
        self.approvals.append((run_id, approved))
        return RunEvent(event="approval.responded", data={"run_id": run_id, "approved": approved})

    def stop(self, run_id):
        self.stops.append(run_id)
        return RunEvent(event="run.stopping", data={"run_id": run_id})

    def close(self):
        self.closed = True

    def interrupt_event_stream(self):
        self.interrupted = True


def _client():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user_id] = lambda: "user-1"
    return TestClient(app)


def test_supervised_run_streams_sophie_events_with_locked_safety_instructions():
    runtime = FakeRuntime()
    with patch(
        "AGI.api.hermes_runtime_router.create_hermes_runtime_from_environment",
        return_value=runtime,
    ):
        response = _client().post(
            "/sophie/runtime/hermes/runs",
            json={"message": "打开备忘录并写下测试内容"},
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: run.started" in response.text
    assert "event: approval.request" in response.text
    assert runtime.invocation.request.input_type == "desktop_command"
    assert "Automatically perform ordinary low-risk local interactions" in runtime.invocation.instructions
    assert "Pause immediately before a sensitive or high-impact action" in runtime.invocation.instructions
    assert "confirmation for these routine mechanics" in runtime.invocation.instructions
    assert runtime.closed is True


def test_explicit_low_risk_app_open_uses_cua_fast_path_without_model_loop():
    runtime = FakeRuntime()
    command = FastDesktopCommand("open_app", "计算器", "com.apple.calculator")
    result = FastDesktopResult(
        command=command,
        duration_ms=620,
        app_name="计算器",
        bundle_id="com.apple.calculator",
        pid=42,
        focused=True,
    )
    executor = SimpleNamespace(execute=lambda parsed: result)
    with (
        patch(
            "AGI.api.hermes_runtime_router.create_hermes_runtime_from_environment",
            return_value=runtime,
        ),
        patch(
            "AGI.api.hermes_runtime_router.CuaDesktopFastPath.from_environment",
            return_value=executor,
        ),
    ):
        response = _client().post(
            "/sophie/runtime/hermes/runs",
            json={"message": "打开计算器"},
        )

    assert response.status_code == 200
    assert "event: run.completed" in response.text
    assert '"route": "desktop_fast_path"' in response.text
    assert '"duration_ms": 620' in response.text
    assert "已打开计算器" in response.text
    assert runtime.invocation is None
    assert runtime.closed is True


def test_published_browser_skill_uses_direct_route_without_model_loop():
    runtime = FakeRuntime()
    command = FastDesktopCommand(
        "open_app",
        "Google Chrome",
        "com.google.Chrome",
        urls=("https://www.google.com/search?q=Hermes",),
    )
    result = FastDesktopResult(
        command=command,
        duration_ms=810,
        app_name="Google Chrome",
        bundle_id="com.google.Chrome",
        pid=43,
        focused=True,
    )
    executor = SimpleNamespace(execute=lambda parsed: result)
    with (
        patch(
            "AGI.api.hermes_runtime_router.create_hermes_runtime_from_environment",
            return_value=runtime,
        ),
        patch(
            "AGI.api.hermes_runtime_router.CuaDesktopFastPath.from_environment",
            return_value=executor,
        ),
    ):
        response = _client().post(
            "/sophie/runtime/hermes/runs",
            json={"message": "浏览器搜索Hermes"},
        )

    assert response.status_code == 200
    assert '"route": "desktop_skill_fast_path"' in response.text
    assert '"skill_id": "desktop-browser-search"' in response.text
    assert "已用浏览器搜索Hermes" in response.text
    assert runtime.invocation is None


def test_supervised_run_can_resolve_approval_and_stop():
    approve_runtime = FakeRuntime()
    stop_runtime = FakeRuntime()
    with patch(
        "AGI.api.hermes_runtime_router.create_hermes_runtime_from_environment",
        side_effect=[approve_runtime, stop_runtime],
    ):
        approved = _client().post(
            "/sophie/runtime/hermes/runs/run_12345/approval",
            json={"approved": True},
        )
        stopped = _client().post("/sophie/runtime/hermes/runs/run_12345/stop")

    assert approved.status_code == 200
    assert approve_runtime.approvals == [("run_12345", True)]
    assert approve_runtime.closed is True
    assert stopped.status_code == 200
    assert stop_runtime.stops == ["run_12345"]
    assert stop_runtime.closed is True


def test_stop_interrupts_the_matching_active_sse_run():
    class BlockingRuntime(FakeRuntime):
        def __init__(self):
            super().__init__()
            self.started = threading.Event()
            self.released = threading.Event()

        def stream(self, invocation):
            self.invocation = invocation
            self.started.set()
            yield RunEvent(event="run.started", data={"run_id": "run_active"})
            self.released.wait(timeout=2)
            yield RunEvent(event="run.cancelled", data={"run_id": "run_active"})

        def stop(self, run_id):
            event = super().stop(run_id)
            self.released.set()
            return event

        def interrupt_event_stream(self):
            super().interrupt_event_stream()
            self.released.set()

    runtime = BlockingRuntime()
    client = _client()
    result = {}
    with patch(
        "AGI.api.hermes_runtime_router.create_hermes_runtime_from_environment",
        return_value=runtime,
    ):
        thread = threading.Thread(
            target=lambda: result.setdefault(
                "response",
                client.post("/sophie/runtime/hermes/runs", json={"message": "observe"}),
            )
        )
        thread.start()
        assert runtime.started.wait(timeout=1)
        time.sleep(0.05)
        stopped = client.post("/sophie/runtime/hermes/runs/run_active/stop")
        thread.join(timeout=2)

    assert stopped.status_code == 200
    assert runtime.interrupted is True
    assert thread.is_alive() is False
    assert "event: run.cancelled" in result["response"].text


def test_desktop_api_rejects_primary_mode_instead_of_bypassing_rollout_guardrails():
    runtime = FakeRuntime(mode="primary")
    with patch(
        "AGI.api.hermes_runtime_router.create_hermes_runtime_from_environment",
        return_value=runtime,
    ):
        response = _client().post(
            "/sophie/runtime/hermes/runs",
            json={"message": "点击确认"},
        )

    assert response.status_code == 409
    assert response.json() == {"detail": "hermes_desktop_mode_not_allowed"}
    assert runtime.invocation is None
    assert runtime.closed is True


def test_approval_endpoint_is_available_only_in_supervised_mode():
    runtime = FakeRuntime(mode="shadow")
    with patch(
        "AGI.api.hermes_runtime_router.create_hermes_runtime_from_environment",
        return_value=runtime,
    ):
        response = _client().post(
            "/sophie/runtime/hermes/runs/run_12345/approval",
            json={"approved": True},
        )

    assert response.status_code == 409
    assert response.json() == {"detail": "hermes_desktop_mode_not_allowed"}
    assert runtime.approvals == []
    assert runtime.closed is True
