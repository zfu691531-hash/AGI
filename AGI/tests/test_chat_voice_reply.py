import unittest
from unittest.mock import patch

from AGI.models.schemas import ChatRequest
from AGI.services.chat_service import AGIChatService


class FakeVoiceService:
    def __init__(self):
        self.calls = []

    def synthesize(self, text: str, output_path: str, voice: str = "default") -> dict:
        self.calls.append((text, output_path, voice))
        return {"audio_path": output_path, "provider": "fake-tts"}


class ChatVoiceReplyTest(unittest.TestCase):
    def test_synthesizes_voice_reply_when_enabled(self):
        service = AGIChatService.__new__(AGIChatService)
        voice_service = FakeVoiceService()
        request = ChatRequest(message="hi", enable_voice_reply=True, voice="zh_female")

        result = service._synthesize_voice_reply(
            "你好",
            request,
            voice_service=voice_service,
            output_dir="/tmp",
        )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["provider"], "fake-tts")
        self.assertEqual(voice_service.calls[0][0], "你好")
        self.assertEqual(voice_service.calls[0][2], "zh_female")

    def test_skips_voice_reply_when_disabled(self):
        service = AGIChatService.__new__(AGIChatService)
        request = ChatRequest(message="hi", enable_voice_reply=False)

        self.assertIsNone(service._synthesize_voice_reply("你好", request, voice_service=FakeVoiceService()))

    @patch("AGI.services.chat_service.sys.platform", "darwin")
    def test_uses_macos_say_without_piper(self):
        service = AGIChatService.__new__(AGIChatService)
        request = ChatRequest(message="hi", enable_voice_reply=True)
        calls = []

        result = service._synthesize_voice_reply(
            "你好",
            request,
            voice_service=None,
            speaker=lambda text: calls.append(text),
        )

        self.assertEqual(result, {"status": "success", "provider": "macos-say"})
        self.assertEqual(calls, ["你好"])


if __name__ == "__main__":
    unittest.main()
