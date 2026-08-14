import asyncio
import unittest
from collections.abc import AsyncIterator

from Sophie.voice.desktop_control import (
    VoiceDesktopController,
    normalize_voice_command,
    parse_sse_frame,
)


class FakeDesktopRuntimeClient:
    def __init__(self) -> None:
        self.approval_resolved = asyncio.Event()
        self.stop_requested = asyncio.Event()
        self.commands: list[tuple[str, str]] = []
        self.approvals: list[tuple[str, bool]] = []
        self.stops: list[str] = []

    async def stream_run(
        self,
        command: str,
        session_id: str,
    ) -> AsyncIterator[tuple[str, dict]]:
        self.commands.append((command, session_id))
        yield "run.started", {"run_id": "run_voice123"}
        yield "approval.request", {
            "run_id": "run_voice123",
            "summary": "点击计算器按钮",
        }
        approved, stopped = await _wait_first(
            self.approval_resolved.wait(),
            self.stop_requested.wait(),
        )
        if stopped:
            yield "run.cancelled", {"run_id": "run_voice123"}
            return
        yield "approval.responded", {"run_id": "run_voice123"}
        yield "run.completed", {
            "run_id": "run_voice123",
            "output": "计算完成",
            "approved": approved,
        }

    async def approve(self, run_id: str, approved: bool) -> None:
        self.approvals.append((run_id, approved))
        self.approval_resolved.set()

    async def stop(self, run_id: str) -> None:
        self.stops.append(run_id)
        self.stop_requested.set()


async def _wait_first(*awaitables) -> tuple[bool, bool]:
    tasks = [asyncio.create_task(item) for item in awaitables]
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    return tasks[0] in done, tasks[1] in done


async def _wait_for(predicate, timeout: float = 1.0) -> None:
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0)


def test_voice_command_normalization_and_sse_parsing_are_deterministic():
    assert normalize_voice_command(" 确认，允许！ ") == "确认允许"


def test_livekit_loopback_worker_does_not_route_through_system_proxy():
    from Sophie.voice.livekit_agent import (
        SophieSherpaRecognizeStream,
        RealtimeSpeechTextFilter,
        disable_loopback_livekit_proxies,
        normalize_realtime_transcript,
        server,
    )

    assert server._http_proxy is None
    environment = {
        "LIVEKIT_URL": "ws://127.0.0.1:7880",
        "HTTP_PROXY": "http://proxy.invalid:8080",
        "HTTPS_PROXY": "http://proxy.invalid:8080",
        "ALL_PROXY": "socks5://proxy.invalid:1080",
        "UNRELATED": "preserved",
    }
    assert disable_loopback_livekit_proxies(environment) is True
    assert environment == {
        "LIVEKIT_URL": "ws://127.0.0.1:7880",
        "UNRELATED": "preserved",
    }
    remote_environment = {
        "LIVEKIT_URL": "wss://voice.example.com",
        "HTTPS_PROXY": "http://proxy.invalid:8080",
    }
    assert disable_loopback_livekit_proxies(remote_environment) is False
    assert "HTTPS_PROXY" in remote_environment
    assert normalize_realtime_transcript("你 并非 是回答语音测试成功") == "你并非是回答语音测试成功"
    assert normalize_realtime_transcript("hello world 你好 世界") == "hello world 你好世界"
    assert SophieSherpaRecognizeStream._merge_transcript("打开浏览器搜索", "搜索上海天气") == "打开浏览器搜索上海天气"
    speech_filter = RealtimeSpeechTextFilter()
    assert speech_filter.feed("先休息[ K") == "先休息"
    assert speech_filter.feed("1 ]，再继续。") == "，再继续。"
    assert speech_filter.feed("别着急 [") == "别着急"
    assert speech_filter.feed("2]。") == "。"
    assert speech_filter.flush() == ""
    assert parse_sse_frame('event: run.started\ndata: {"run_id":"run_1"}') == (
        "run.started",
        {"run_id": "run_1"},
    )
    assert parse_sse_frame("event: broken\ndata: nope") is None


class VoiceDesktopControllerTest(unittest.IsolatedAsyncioTestCase):
    async def test_run_requires_an_explicit_exact_approval_phrase(self):
        client = FakeDesktopRuntimeClient()
        events = []

        async def on_event(event, payload):
            events.append((event, payload))

        controller = VoiceDesktopController(
            client=client,
            session_id="voice-session",
            on_event=on_event,
            enabled=True,
        )

        started = await controller.handle_utterance("打开计算器并计算一百二十三乘四百五十六")
        self.assertEqual(started.action, "started")
        await _wait_for(lambda: controller.pending_approval)

        ambiguous = await controller.handle_utterance("可以帮我再看看吗")
        self.assertEqual(ambiguous.action, "needs_decision")
        self.assertEqual(client.approvals, [])

        approved = await controller.handle_utterance("确认允许")
        self.assertEqual(approved.action, "approved")
        self.assertEqual(client.approvals, [("run_voice123", True)])
        await _wait_for(lambda: not controller.busy)
        self.assertEqual(
            [event for event, _ in events],
            ["run.started", "approval.request", "approval.responded", "run.completed"],
        )

    async def test_stop_and_mode_switch_fail_safe(self):
        client = FakeDesktopRuntimeClient()

        async def on_event(_event, _payload):
            return None

        controller = VoiceDesktopController(
            client=client,
            session_id="voice-session",
            on_event=on_event,
        )
        passthrough = await controller.handle_utterance("今天天气怎么样")
        self.assertFalse(passthrough.handled)

        enabled = await controller.handle_utterance("开启电脑控制")
        self.assertEqual(enabled.action, "mode_enabled")
        await controller.handle_utterance("打开备忘录")
        await _wait_for(lambda: controller.pending_approval)

        stopped = await controller.handle_utterance("紧急停止")
        self.assertEqual(stopped.action, "stopped")
        self.assertEqual(client.stops, ["run_voice123"])
        await _wait_for(lambda: not controller.busy)

        disabled = await controller.handle_utterance("切换到聊天模式")
        self.assertEqual(disabled.action, "mode_disabled")
        self.assertFalse(controller.enabled)
