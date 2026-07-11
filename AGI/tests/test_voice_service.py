import unittest

from AGI.services.voice_service import AGIVoiceService
from AGI.voice.contracts import AsrResult, TtsResult


class FakeAsr:
    def transcribe(self, audio_path, options=None):
        return AsrResult(text="打开浏览器", language="zh", duration_ms=1, provider="fake-asr")


class FakeTts:
    def synthesize(self, text, output_path, options=None):
        return TtsResult(audio_path=output_path, mime_type="audio/wav", duration_ms=1, provider="fake-tts")


class VoiceServiceTest(unittest.TestCase):
    def test_transcribe_delegates_to_asr_provider(self):
        service = AGIVoiceService(asr_provider=FakeAsr(), tts_provider=FakeTts())

        result = service.transcribe("/tmp/input.wav")

        self.assertEqual(result["text"], "打开浏览器")
        self.assertEqual(result["provider"], "fake-asr")

    def test_synthesize_delegates_to_tts_provider(self):
        service = AGIVoiceService(asr_provider=FakeAsr(), tts_provider=FakeTts())

        result = service.synthesize("你好", "/tmp/out.wav")

        self.assertEqual(result["audio_path"], "/tmp/out.wav")
        self.assertEqual(result["provider"], "fake-tts")


if __name__ == "__main__":
    unittest.main()
