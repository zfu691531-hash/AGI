"""Realtime-voice bridge for Sophie's supervised desktop runtime.

This module deliberately talks to the Sophie compatibility API rather than
Hermes directly.  The API remains the single place that enforces the loopback,
toolset, rollout-mode, and per-action approval policy.
"""

from __future__ import annotations

import asyncio
import codecs
import json
import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import aiohttp


logger = logging.getLogger(__name__)

DesktopEventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]
VoiceDesktopAction = Literal[
    "not_handled",
    "mode_enabled",
    "mode_disabled",
    "started",
    "approved",
    "denied",
    "stopped",
    "busy",
    "needs_decision",
    "idle",
]

_APPROVE_PHRASES = frozenset({"允许", "允许执行", "确认", "确认执行", "确认允许", "批准", "同意"})
_DENY_PHRASES = frozenset({"拒绝", "拒绝执行", "不允许", "不要执行", "取消这一步"})
_STOP_PHRASES = frozenset({"停止", "停下", "停止操作", "停止任务", "紧急停止", "取消任务"})
_ENABLE_PHRASES = frozenset({"开启电脑控制", "打开电脑控制", "进入电脑控制模式"})
_DISABLE_PHRASES = frozenset({"关闭电脑控制", "退出电脑控制", "切换到聊天模式"})


class VoiceDesktopRuntimeError(RuntimeError):
    pass


class VoiceDesktopRuntimeClient(Protocol):
    async def stream_run(
        self,
        command: str,
        session_id: str,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]: ...

    async def approve(self, run_id: str, approved: bool) -> None: ...

    async def stop(self, run_id: str) -> None: ...


@dataclass(frozen=True)
class VoiceDesktopReply:
    handled: bool
    action: VoiceDesktopAction
    speech: str = ""


def normalize_voice_command(text: str) -> str:
    return re.sub(r"[\s，。！？!?、,.；;：:]+", "", text.strip().lower())


def parse_sse_frame(frame: str) -> tuple[str, dict[str, Any]] | None:
    event = "message"
    data: list[str] = []
    for line in frame.splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())
    if not data:
        return None
    try:
        payload = json.loads("\n".join(data))
    except (TypeError, ValueError):
        return None
    return (event, payload) if isinstance(payload, dict) else None


class SophieDesktopRuntimeHttpClient:
    """Async client for the local, authenticated-by-process Sophie API."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        if not self.base_url.startswith(("http://127.0.0.1:", "http://localhost:")):
            raise ValueError("voice_desktop_runtime_must_be_loopback")

    async def stream_run(
        self,
        command: str,
        session_id: str,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=300)
        decoder = codecs.getincrementaldecoder("utf-8")()
        buffer = ""
        async with aiohttp.ClientSession(timeout=timeout) as client:
            async with client.post(
                f"{self.base_url}/sophie/runtime/hermes/runs",
                json={"message": command, "session_id": session_id},
            ) as response:
                if response.status >= 400:
                    raise VoiceDesktopRuntimeError(f"desktop_run_rejected:{response.status}")
                async for raw in response.content.iter_any():
                    buffer += decoder.decode(raw)
                    buffer = buffer.replace("\r\n", "\n")
                    while "\n\n" in buffer:
                        frame, buffer = buffer.split("\n\n", 1)
                        parsed = parse_sse_frame(frame)
                        if parsed:
                            yield parsed
                buffer += decoder.decode(b"", final=True)
                parsed = parse_sse_frame(buffer)
                if parsed:
                    yield parsed

    async def approve(self, run_id: str, approved: bool) -> None:
        await self._post(
            f"/sophie/runtime/hermes/runs/{run_id}/approval",
            {"approved": approved},
        )

    async def stop(self, run_id: str) -> None:
        await self._post(f"/sophie/runtime/hermes/runs/{run_id}/stop", None)

    async def _post(self, path: str, body: dict[str, Any] | None) -> None:
        timeout = aiohttp.ClientTimeout(total=15, connect=5)
        async with aiohttp.ClientSession(timeout=timeout) as client:
            async with client.post(f"{self.base_url}{path}", json=body) as response:
                if response.status >= 400:
                    raise VoiceDesktopRuntimeError(
                        f"desktop_control_rejected:{response.status}"
                    )
                await response.read()


class VoiceDesktopController:
    """Own one voice session's desktop run and its explicit approval state."""

    def __init__(
        self,
        *,
        client: VoiceDesktopRuntimeClient,
        session_id: str,
        on_event: DesktopEventCallback,
        enabled: bool = False,
    ) -> None:
        self.client = client
        self.session_id = session_id
        self.on_event = on_event
        self.enabled = enabled
        self.active_run_id: str | None = None
        self.pending_approval = False
        self._run_task: asyncio.Task[None] | None = None
        self._stop_requested = False
        self._lock = asyncio.Lock()

    @property
    def busy(self) -> bool:
        return self._run_task is not None and not self._run_task.done()

    async def handle_utterance(self, text: str) -> VoiceDesktopReply:
        command = text.strip()
        normalized = normalize_voice_command(command)
        if not normalized:
            return VoiceDesktopReply(False, "not_handled")

        if normalized in _ENABLE_PHRASES:
            self.enabled = True
            return VoiceDesktopReply(
                True,
                "mode_enabled",
                "电脑控制已开启。普通操作会直接执行；涉及隐私或高风险动作时我会先确认。",
            )
        if normalized in _DISABLE_PHRASES:
            await self.stop()
            self.enabled = False
            return VoiceDesktopReply(True, "mode_disabled", "电脑控制已关闭，已切换到聊天模式。")
        if not self.enabled:
            return VoiceDesktopReply(False, "not_handled")

        if normalized in _STOP_PHRASES:
            if await self.stop():
                return VoiceDesktopReply(True, "stopped", "已请求停止当前电脑任务。")
            return VoiceDesktopReply(True, "idle", "当前没有正在执行的电脑任务。")

        if self.pending_approval:
            if normalized in _APPROVE_PHRASES:
                return await self.resolve_approval(True)
            if normalized in _DENY_PHRASES:
                return await self.resolve_approval(False)
            return VoiceDesktopReply(
                True,
                "needs_decision",
                "我正在等待这一步的决定。请明确说确认允许、拒绝执行，或者停止任务。",
            )

        if self.busy:
            return VoiceDesktopReply(
                True,
                "busy",
                "当前电脑任务仍在执行。你可以说停止任务。",
            )

        await self.start(command)
        # Fast paths often finish before a spoken acknowledgement can start.
        # The voice agent schedules a delayed progress cue only if the task is
        # still running, avoiding a redundant three-second TTS response.
        return VoiceDesktopReply(True, "started")

    async def set_enabled(self, enabled: bool) -> VoiceDesktopReply:
        if enabled:
            self.enabled = True
            return VoiceDesktopReply(True, "mode_enabled", "电脑控制已开启。")
        await self.stop()
        self.enabled = False
        return VoiceDesktopReply(True, "mode_disabled", "电脑控制已关闭。")

    async def start(self, command: str) -> None:
        async with self._lock:
            if self.busy:
                raise VoiceDesktopRuntimeError("desktop_run_already_active")
            self._stop_requested = False
            self._run_task = asyncio.create_task(
                self._consume(command),
                name="sophie-voice-desktop-run",
            )

    async def resolve_approval(self, approved: bool) -> VoiceDesktopReply:
        run_id = self.active_run_id
        if not self.pending_approval or not run_id:
            return VoiceDesktopReply(True, "idle", "当前没有等待确认的电脑操作。")
        await self.client.approve(run_id, approved)
        self.pending_approval = False
        return VoiceDesktopReply(
            True,
            "approved" if approved else "denied",
            "已确认允许，继续执行。" if approved else "已拒绝这一步，等待任务安全结束。",
        )

    async def stop(self) -> bool:
        if not self.busy:
            return False
        self._stop_requested = True
        run_id = self.active_run_id
        if run_id:
            await self.client.stop(run_id)
        return True

    async def close(self) -> None:
        task = self._run_task
        if task is None or task.done():
            return
        try:
            await self.stop()
            await asyncio.wait_for(asyncio.shield(task), timeout=5)
        except (TimeoutError, VoiceDesktopRuntimeError):
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _consume(self, command: str) -> None:
        current_task = asyncio.current_task()
        try:
            async for event, payload in self.client.stream_run(command, self.session_id):
                run_id = payload.get("run_id")
                if event == "run.started" and isinstance(run_id, str):
                    self.active_run_id = run_id
                    if self._stop_requested:
                        await self.client.stop(run_id)
                elif event == "approval.request":
                    self.pending_approval = True
                elif event == "approval.responded":
                    self.pending_approval = False
                await self._notify(event, payload)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Voice desktop run failed: %s", type(exc).__name__)
            await self._notify("run.failed", {"error": "voice_desktop_runtime_unavailable"})
        finally:
            self.active_run_id = None
            self.pending_approval = False
            self._stop_requested = False
            if self._run_task is current_task:
                self._run_task = None

    async def _notify(self, event: str, payload: dict[str, Any]) -> None:
        try:
            await self.on_event(event, payload)
        except Exception:
            logger.warning("Could not publish voice desktop event %s", event, exc_info=True)
