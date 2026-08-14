"""Loopback-only Hermes Agent adapter for Sophie's replaceable runtime port."""

from __future__ import annotations

import json
import os
import queue
import re
import threading
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlparse

import httpx
from httpx_sse import connect_sse

from Sophie.contracts import RunEvent, RuntimeCapabilities, RuntimeInvocation


HermesRuntimeMode = Literal["disabled", "shadow", "supervised", "primary"]
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_TERMINAL_EVENTS = frozenset({"run.completed", "run.failed", "run.cancelled"})
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|authorization|cookie|password|secret|token)\b\s*[:=]\s*([^\s,;]+)"
)
_BEARER_TOKEN = re.compile(r"(?i)\bBearer\s+[^\s,;]+")
_SAFE_DESKTOP_ACTIONS = frozenset({
    "launch_app", "list_apps", "list_windows", "focus_app", "bring_to_front",
    "capture", "get_window_state", "click", "double_click", "right_click",
    "type_text", "press_key", "hotkey", "scroll", "drag", "wait",
    "invoke_menu", "set_value", "page",
})


class HermesRuntimeConfigurationError(ValueError):
    pass


class HermesRuntimeError(RuntimeError):
    def __init__(self, code: str, *, status_code: int | None = None):
        super().__init__(code)
        self.code = code
        self.status_code = status_code


@dataclass(frozen=True)
class HermesRuntimeConfig:
    mode: HermesRuntimeMode = "disabled"
    base_url: str = "http://127.0.0.1:8642"
    api_key: str = field(default="", repr=False)
    model: str = "hermes-agent"
    timeout_seconds: float = 120.0

    def __post_init__(self) -> None:
        if self.mode not in {"disabled", "shadow", "supervised", "primary"}:
            raise HermesRuntimeConfigurationError("invalid_hermes_runtime_mode")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or parsed.hostname not in _LOOPBACK_HOSTS:
            raise HermesRuntimeConfigurationError("hermes_runtime_must_be_loopback")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise HermesRuntimeConfigurationError("invalid_hermes_runtime_url")
        if self.mode != "disabled" and not self.api_key.strip():
            raise HermesRuntimeConfigurationError("hermes_runtime_api_key_required")
        if not self.model.strip() or len(self.model) > 160:
            raise HermesRuntimeConfigurationError("invalid_hermes_runtime_model")
        if not 1 <= float(self.timeout_seconds) <= 1800:
            raise HermesRuntimeConfigurationError("invalid_hermes_runtime_timeout")

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str] | None = None,
    ) -> "HermesRuntimeConfig":
        values = environment if environment is not None else os.environ
        raw_timeout = values.get("SOPHIE_HERMES_TIMEOUT_SECONDS", "120")
        try:
            timeout_seconds = float(raw_timeout)
        except (TypeError, ValueError) as exc:
            raise HermesRuntimeConfigurationError("invalid_hermes_runtime_timeout") from exc
        return cls(
            mode=values.get("SOPHIE_HERMES_RUNTIME_MODE", "disabled").strip().lower(),  # type: ignore[arg-type]
            base_url=values.get("SOPHIE_HERMES_BASE_URL", "http://127.0.0.1:8642").strip().rstrip("/"),
            api_key=values.get("SOPHIE_HERMES_API_KEY", "").strip(),
            model=values.get("SOPHIE_HERMES_MODEL", "hermes-agent").strip(),
            timeout_seconds=timeout_seconds,
        )

    @property
    def enabled(self) -> bool:
        return self.mode != "disabled"


class HermesRuntimeAdapter:
    """Translate Hermes Runs API traffic into Sophie-owned runtime events."""

    runtime_id = "hermes-agent"

    def __init__(
        self,
        config: HermesRuntimeConfig,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self.config = config
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=config.base_url,
            timeout=config.timeout_seconds,
            follow_redirects=False,
            trust_env=False,
        )
        self._stop_requested = threading.Event()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def inspect(self) -> RuntimeCapabilities:
        if not self.config.enabled:
            return RuntimeCapabilities(runtime_id=self.runtime_id)
        try:
            health = self._client.get("/health")
            health.raise_for_status()
            response = self._client.get("/v1/capabilities", headers=self._headers())
            response.raise_for_status()
            payload = response.json()
            features = payload.get("features", {}) if isinstance(payload, dict) else {}
            toolsets_response = self._client.get("/v1/toolsets", headers=self._headers())
            toolsets_response.raise_for_status()
            toolsets = self._decode_toolsets(toolsets_response.json())
            streaming = bool(features.get("run_submission") and features.get("run_events_sse"))
            cancellation = bool(features.get("run_stop"))
            approval = bool(features.get("run_approval_response") or features.get("run_approval"))
            session_continuity = bool(
                features.get("session_continuity")
                or features.get("session_resources")
                or payload.get("session_key_header")
            )
            ready = streaming and cancellation and approval
            return RuntimeCapabilities(
                runtime_id=self.runtime_id,
                available=True,
                streaming=streaming,
                cancellation=cancellation,
                approval=approval,
                session_continuity=session_continuity,
                desktop_control=any(
                    row.get("name") == "computer_use" and row.get("enabled")
                    for row in toolsets
                ),
                status="ready" if ready else "degraded",
            )
        except (httpx.HTTPError, TypeError, ValueError):
            return RuntimeCapabilities(runtime_id=self.runtime_id)

    def stream(self, invocation: RuntimeInvocation) -> Iterator[RunEvent]:
        self._require_enabled()
        if self.config.mode in {"shadow", "supervised"}:
            self._assert_tool_policy()
        request = invocation.request
        body: dict[str, object] = {
            "input": request.message,
            "session_id": request.session_id,
            "model": invocation.model or self.config.model,
        }
        if invocation.instructions:
            body["instructions"] = invocation.instructions
        if invocation.conversation_history:
            body["conversation_history"] = [
                message.model_dump(exclude={"contract_version"})
                for message in invocation.conversation_history
            ]

        response = self._request("POST", "/v1/runs", json=body)
        try:
            payload = response.json()
            run_id = str(payload["run_id"])
        except (KeyError, TypeError, ValueError) as exc:
            raise HermesRuntimeError("invalid_hermes_run_response") from exc
        if not run_id.startswith("run_") or len(run_id) > 160:
            raise HermesRuntimeError("invalid_hermes_run_id")

        yield RunEvent(
            event="run.started",
            data={
                "run_id": run_id,
                "request_id": request.request_id,
                "runtime": self.runtime_id,
            },
        )

        # httpx cannot reliably interrupt a blocking socket read by closing the
        # client from another request thread. Keep that read in a daemon worker
        # and let the Sophie-facing generator poll the cancellation flag. This
        # makes the stop endpoint responsive even when Hermes emits no more SSE.
        stream_items: queue.Queue[tuple[str, object]] = queue.Queue()

        def read_upstream_events() -> None:
            try:
                with connect_sse(
                    self._client,
                    "GET",
                    f"/v1/runs/{run_id}/events",
                    headers=self._headers(),
                ) as event_source:
                    event_source.response.raise_for_status()
                    for server_event in event_source.iter_sse():
                        stream_items.put(("event", server_event))
            except (httpx.HTTPError, RuntimeError) as exc:
                stream_items.put(("error", exc))
            finally:
                stream_items.put(("done", None))

        threading.Thread(
            target=read_upstream_events,
            name=f"hermes-events-{run_id}",
            daemon=True,
        ).start()

        terminal_seen = False
        while True:
            if self._stop_requested.is_set():
                yield RunEvent(
                    event="run.cancelled",
                    data={
                        "run_id": run_id,
                        "request_id": request.request_id,
                        "runtime": self.runtime_id,
                    },
                )
                return
            try:
                item_type, item = stream_items.get(timeout=0.1)
            except queue.Empty:
                continue
            if item_type == "done":
                break
            if item_type == "error":
                exc = item
                if self._stop_requested.is_set():
                    continue
                raise HermesRuntimeError(
                    "hermes_event_stream_failed",
                    status_code=getattr(getattr(exc, "response", None), "status_code", None),
                ) from exc
            if item_type != "event" or not getattr(item, "data", None):
                continue
            event = self._decode_event(item.data, run_id, request.request_id)
            if event is None:
                continue
            terminal_seen = terminal_seen or event.event in _TERMINAL_EVENTS
            yield event
            if terminal_seen:
                return

        if not terminal_seen:
            if self._stop_requested.is_set():
                yield RunEvent(
                    event="run.cancelled",
                    data={
                        "run_id": run_id,
                        "request_id": request.request_id,
                        "runtime": self.runtime_id,
                    },
                )
                return
            try:
                status = self._request("GET", f"/v1/runs/{run_id}").json()
            except (TypeError, ValueError) as exc:
                raise HermesRuntimeError("invalid_hermes_run_status") from exc
            yield self._status_event(status, run_id, request.request_id)

    def approve(self, run_id: str, approved: bool) -> RunEvent:
        self._require_enabled()
        if self.config.mode == "shadow":
            raise HermesRuntimeError("hermes_shadow_approval_forbidden")
        self._validate_run_id(run_id)
        self._request(
            "POST",
            f"/v1/runs/{run_id}/approval",
            json={"choice": "once" if approved else "deny"},
        )
        return RunEvent(
            event="approval.responded",
            data={"run_id": run_id, "approved": approved, "runtime": self.runtime_id},
        )

    def stop(self, run_id: str) -> RunEvent:
        self._require_enabled()
        self._validate_run_id(run_id)
        self._request("POST", f"/v1/runs/{run_id}/stop")
        self._stop_requested.set()
        return RunEvent(
            event="run.stopping",
            data={"run_id": run_id, "runtime": self.runtime_id},
        )

    def interrupt_event_stream(self) -> None:
        """Unblock a local SSE reader after the upstream stop is accepted."""
        self._stop_requested.set()
        if self._owns_client:
            self._client.close()

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            response = self._client.request(method, path, headers=self._headers(), **kwargs)
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as exc:
            raise HermesRuntimeError(
                "hermes_request_rejected",
                status_code=exc.response.status_code,
            ) from exc
        except httpx.HTTPError as exc:
            raise HermesRuntimeError("hermes_runtime_unreachable") from exc

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.config.api_key}"}

    def _require_enabled(self) -> None:
        if not self.config.enabled:
            raise HermesRuntimeError("hermes_runtime_disabled")

    def _assert_tool_policy(self) -> None:
        """Fail closed around the two non-primary rollout modes."""
        try:
            rows = self._decode_toolsets(self._request("GET", "/v1/toolsets").json())
        except (TypeError, ValueError) as exc:
            raise HermesRuntimeError("invalid_hermes_toolset_response") from exc
        enabled_rows: list[dict[str, object]] = []
        for row in rows:
            if not row.get("enabled"):
                continue
            enabled_rows.append(row)
            tools = row.get("tools")
            if not isinstance(tools, list):
                raise HermesRuntimeError("invalid_hermes_toolset_response")
        if self.config.mode == "shadow" and enabled_rows:
            raise HermesRuntimeError("hermes_shadow_tools_enabled")
        if self.config.mode == "supervised":
            if len(enabled_rows) != 1 or enabled_rows[0].get("name") != "computer_use":
                raise HermesRuntimeError("hermes_supervised_toolset_policy_failed")
            if enabled_rows[0].get("tools") != ["computer_use"]:
                raise HermesRuntimeError("hermes_supervised_toolset_policy_failed")

    @staticmethod
    def _decode_toolsets(payload: object) -> list[dict[str, object]]:
        rows = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("invalid_hermes_toolset_response")
        return rows

    @staticmethod
    def _validate_run_id(run_id: str) -> None:
        if not run_id.startswith("run_") or not re.fullmatch(r"[A-Za-z0-9_-]{5,160}", run_id):
            raise HermesRuntimeError("invalid_hermes_run_id")

    @classmethod
    def _decode_event(
        cls,
        raw_data: str,
        run_id: str,
        request_id: str,
    ) -> RunEvent | None:
        try:
            payload = json.loads(raw_data)
        except (TypeError, ValueError):
            return None
        if not isinstance(payload, dict):
            return None
        source_event = str(payload.get("event") or "runtime.progress")
        base = {"run_id": run_id, "request_id": request_id, "runtime": cls.runtime_id}

        if source_event == "message.delta":
            return RunEvent(event="message.delta", data={**base, "content": cls._safe_text(payload.get("delta"))})
        if source_event in {"tool.started", "tool.completed", "tool.failed", "tool.progress"}:
            metadata = cls._safe_desktop_tool_metadata(payload)
            return RunEvent(
                event=source_event,
                data={
                    **base,
                    "tool_name": cls._safe_text(payload.get("tool_name"), limit=160),
                    "status": source_event.removeprefix("tool."),
                    **metadata,
                },
            )
        if source_event == "approval.request":
            summary = payload.get("description") or payload.get("reason") or payload.get("command") or "Hermes 请求执行受保护操作。"
            return RunEvent(
                event=source_event,
                data={**base, "summary": cls._safe_text(summary), "choices": ["approve", "deny"]},
            )
        if source_event == "approval.responded":
            return RunEvent(event=source_event, data={**base, "status": "resolved"})
        if source_event in {"subagent.start", "subagent.complete"}:
            return RunEvent(
                event=source_event,
                data={
                    **base,
                    "status": cls._safe_text(payload.get("status"), limit=80),
                    "child_session_id": cls._safe_text(payload.get("child_session_id"), limit=160),
                },
            )
        if source_event == "run.completed":
            usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            return RunEvent(
                event=source_event,
                data={**base, "output": cls._safe_text(payload.get("output"), limit=100_000), "usage": usage},
            )
        if source_event == "run.failed":
            return RunEvent(event=source_event, data={**base, "error": cls._safe_text(payload.get("error"))})
        if source_event == "run.cancelled":
            return RunEvent(event=source_event, data=base)
        return RunEvent(event="runtime.progress", data={**base, "source_event": source_event[:100]})

    @classmethod
    def _status_event(cls, payload: object, run_id: str, request_id: str) -> RunEvent:
        status = payload.get("status") if isinstance(payload, dict) else None
        base = {"run_id": run_id, "request_id": request_id, "runtime": cls.runtime_id}
        if status == "completed":
            return RunEvent(
                event="run.completed",
                data={
                    **base,
                    "output": cls._safe_text(payload.get("output"), limit=100_000),
                    "usage": payload.get("usage") if isinstance(payload.get("usage"), dict) else {},
                },
            )
        if status == "cancelled":
            return RunEvent(event="run.cancelled", data=base)
        return RunEvent(
            event="run.failed",
            data={**base, "error": cls._safe_text(payload.get("error") if isinstance(payload, dict) else None)},
        )

    @staticmethod
    def _safe_text(value: object, *, limit: int = 1000) -> str:
        text = str(value or "")[:limit]
        text = _BEARER_TOKEN.sub("Bearer [REDACTED]", text)
        return _SECRET_ASSIGNMENT.sub(lambda match: f"{match.group(1)}=[REDACTED]", text)

    @classmethod
    def _safe_desktop_tool_metadata(cls, payload: Mapping[str, object]) -> dict[str, object]:
        if payload.get("tool_name") != "computer_use":
            return {}
        arguments = payload.get("args")
        if not isinstance(arguments, dict):
            return {}
        action = arguments.get("action")
        if not isinstance(action, str) or action not in _SAFE_DESKTOP_ACTIONS:
            return {}
        metadata: dict[str, object] = {"desktop_action": action}
        bundle_id = arguments.get("bundle_id")
        if isinstance(bundle_id, str) and re.fullmatch(r"[A-Za-z0-9.-]{3,160}", bundle_id):
            metadata["bundle_id"] = bundle_id
        app = arguments.get("app")
        if isinstance(app, str) and re.fullmatch(r"[\w\u3400-\u9fff .+&()（）-]{1,80}", app):
            metadata["app"] = app
        keys = arguments.get("keys")
        if isinstance(keys, list) and 1 <= len(keys) <= 6 and all(
            isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,20}", key)
            for key in keys
        ):
            metadata["keys"] = keys
        return metadata


def create_hermes_runtime_from_environment(
    environment: Mapping[str, str] | None = None,
    *,
    client: httpx.Client | None = None,
) -> HermesRuntimeAdapter | None:
    config = HermesRuntimeConfig.from_environment(environment)
    if not config.enabled:
        return None
    return HermesRuntimeAdapter(config, client=client)
