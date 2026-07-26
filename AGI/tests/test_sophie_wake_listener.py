import tempfile
import unittest
from pathlib import Path

from Sophie.runtime.wake_listener import (
    FFmpegChunkRecorder,
    LocalVoiceCommandHandler,
    MacOSSpeaker,
    MacOSWindowActivator,
    WhisperWakeRuntime,
    WakeListener,
    WakeState,
)
from Sophie.services.local_voice_responder import LocalChatAndNewsResponder
from Sophie.services.request_orchestrator import DirectResponse
from AGI.skills.core.base import SkillResult
from AGI.voice.contracts import AsrResult


class SophieWakeListenerTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.activations = []
        self.notifications = []
        self.listener = WakeListener(
            command_sender=lambda text: self.sent.append(text),
            window_activator=lambda: self.activations.append(True),
            wake_notifier=lambda: self.notifications.append("我在"),
        )

    def test_ignores_transcript_without_wake_phrase(self):
        event = self.listener.process_transcript("今天天气不错")

        self.assertIsNone(event)
        self.assertEqual(self.listener.state, WakeState.LISTENING_WAKE)
        self.assertEqual(self.sent, [])

    def test_wake_phrase_activates_window_and_enters_command_mode(self):
        event = self.listener.process_transcript("嘿，苏菲")

        self.assertEqual(event.state, WakeState.AWAKE)
        self.assertEqual(self.listener.state, WakeState.LISTENING_COMMAND)
        self.assertEqual(self.activations, [True])
        self.assertEqual(self.notifications, ["我在"])

    def test_recognizes_common_asr_wake_variants(self):
        for phrase in ("嗨，苏菲", "Hey Sophie", "嘿 Sophie"):
            self.listener.reset()
            event = self.listener.process_transcript(phrase)
            self.assertEqual(event.state, WakeState.AWAKE, phrase)

    def test_recognizes_wake_phrase_split_across_chunks(self):
        self.assertIsNone(self.listener.process_transcript("嘿"))

        event = self.listener.process_transcript("苏菲")

        self.assertEqual(event.state, WakeState.AWAKE)
        self.assertEqual(self.activations, [True])

    def test_command_after_wake_is_sent_and_listener_resets(self):
        self.listener.process_transcript("嘿，苏菲")

        event = self.listener.process_transcript("打开微信")

        self.assertEqual(event.state, WakeState.PROCESSING)
        self.assertEqual(self.sent, ["打开微信"])
        self.assertEqual(self.listener.state, WakeState.LISTENING_WAKE)

    def test_wake_phrase_and_command_can_arrive_in_one_transcript(self):
        event = self.listener.process_transcript("嘿苏菲，打开浏览器")

        self.assertEqual(event.state, WakeState.PROCESSING)
        self.assertEqual(self.activations, [True])
        self.assertEqual(self.sent, ["打开浏览器"])
        self.assertEqual(self.listener.state, WakeState.LISTENING_WAKE)
        self.assertEqual(self.notifications, [])

    def test_empty_command_keeps_listener_waiting_for_command(self):
        self.listener.process_transcript("嘿苏菲")

        event = self.listener.process_transcript("   ")

        self.assertIsNone(event)
        self.assertEqual(self.listener.state, WakeState.LISTENING_COMMAND)


class SophieWakeRuntimeBoundaryTest(unittest.TestCase):
    def test_ffmpeg_recorder_uses_fixed_avfoundation_arguments(self):
        calls = []
        recorder = FFmpegChunkRecorder(
            binary_path="/opt/ffmpeg",
            audio_device="2",
            chunk_seconds=3,
            runner=lambda argv: calls.append(argv),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "chunk.wav"
            recorder.record(output)

        self.assertEqual(calls[0][0], "/opt/ffmpeg")
        self.assertIn(":2", calls[0])
        self.assertIn("3", calls[0])
        self.assertEqual(calls[0][-1], str(output))

    def test_window_activator_opens_only_configured_sophie_url(self):
        calls = []
        activator = MacOSWindowActivator(
            ui_url="http://127.0.0.1:3020",
            runner=lambda argv: calls.append(argv),
        )

        activator()

        self.assertEqual(calls, [["open", "http://127.0.0.1:3020"]])

    def test_speaker_uses_macos_say_with_text_as_one_argument(self):
        calls = []
        speaker = MacOSSpeaker(runner=lambda argv: calls.append(argv))

        speaker("已经为你打开微信。")

        self.assertEqual(calls, [["say", "已经为你打开微信。"]])

    def test_local_command_handler_uses_direct_response_and_speaks(self):
        spoken = []

        class FakeOrchestrator:
            def handle(self, text, user_id, session_uuid):
                return DirectResponse(answer=f"完成：{text}")

        handler = LocalVoiceCommandHandler(
            orchestrator=FakeOrchestrator(),
            speaker=lambda text: spoken.append(text),
            fallback_responder=lambda _text: "fallback",
        )

        answer = handler("打开微信")

        self.assertEqual(answer, "完成：打开微信")
        self.assertEqual(spoken, ["完成：打开微信"])

    def test_local_command_handler_uses_fallback_for_chat(self):
        spoken = []

        class FakeOrchestrator:
            def handle(self, text, user_id, session_uuid):
                return None

        handler = LocalVoiceCommandHandler(
            orchestrator=FakeOrchestrator(),
            speaker=lambda text: spoken.append(text),
            fallback_responder=lambda text: f"本地回答：{text}",
        )

        answer = handler("你好")

        self.assertEqual(answer, "本地回答：你好")
        self.assertEqual(spoken, ["本地回答：你好"])


class LocalChatAndNewsResponderTest(unittest.TestCase):
    def test_general_chat_uses_configured_chat_provider(self):
        class FakeProvider:
            def __init__(self):
                self.messages = []

            def chat(self, messages, **kwargs):
                self.messages = messages
                return "你好，我是苏菲。"

        provider = FakeProvider()
        responder = LocalChatAndNewsResponder(chat_provider=provider, news_skill=None)

        answer = responder("你好")

        self.assertEqual(answer, "你好，我是苏菲。")
        self.assertIn("你好", provider.messages[-1]["content"])

    def test_authentication_value_is_redacted_before_voice_provider(self):
        class FakeProvider:
            def __init__(self):
                self.messages = []

            def chat(self, messages, **kwargs):
                self.messages = messages
                return "请继续。"

        provider = FakeProvider()
        responder = LocalChatAndNewsResponder(chat_provider=provider, news_skill=None)

        responder("密码: never-send-this")

        self.assertNotIn("never-send-this", str(provider.messages))
        self.assertIn("[密码_1]", str(provider.messages))

    def test_news_fetches_sources_before_local_summary(self):
        class FakeProvider:
            def __init__(self):
                self.messages = []

            def chat(self, messages, **kwargs):
                self.messages = messages
                return "今天的重要新闻是示例发布。"

        class FakeNewsSkill:
            def run(self, context):
                return SkillResult(
                    skill_name="news_research",
                    title="新闻检索",
                    content="1. 示例新闻\n链接：https://example.com/news",
                )

        provider = FakeProvider()
        responder = LocalChatAndNewsResponder(
            chat_provider=provider,
            news_skill=FakeNewsSkill(),
        )

        answer = responder("今天有什么新闻")

        self.assertEqual(answer, "今天的重要新闻是示例发布。")
        self.assertIn("https://example.com/news", provider.messages[0]["content"])


class WhisperWakeRuntimeTest(unittest.TestCase):
    def test_run_once_records_transcribes_dispatches_and_removes_audio(self):
        recorded_paths = []

        class FakeRecorder:
            def record(self, output_path):
                recorded_paths.append(output_path)
                output_path.write_bytes(b"wav")

        class FakeAsr:
            def transcribe(self, audio_path):
                self.audio_path = audio_path
                return AsrResult(
                    text="嘿苏菲，打开浏览器",
                    language="zh",
                    duration_ms=1,
                    provider="fake",
                )

        sent = []
        listener = WakeListener(
            command_sender=lambda text: sent.append(text),
            window_activator=lambda: None,
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime = WhisperWakeRuntime(
                recorder=FakeRecorder(),
                asr_provider=FakeAsr(),
                listener=listener,
                temp_dir=Path(temp_dir),
            )
            event = runtime.run_once()

        self.assertEqual(event.command, "打开浏览器")
        self.assertEqual(sent, ["打开浏览器"])
        self.assertFalse(recorded_paths[0].exists())


if __name__ == "__main__":
    unittest.main()
