import unittest

from AGI.voice.contracts import AsrResult, TtsResult, VoiceRuntimeOptions


class VoiceContractsTest(unittest.TestCase):
    def test_asr_result_to_dict(self):
        result = AsrResult(text="打开浏览器", language="zh", duration_ms=42, provider="fake")

        self.assertEqual(
            result.to_dict(),
            {
                "text": "打开浏览器",
                "language": "zh",
                "duration_ms": 42,
                "provider": "fake",
                "metadata": {},
            },
        )

    def test_tts_result_to_dict(self):
        result = TtsResult(audio_path="/tmp/a.wav", mime_type="audio/wav", duration_ms=31, provider="fake")

        self.assertEqual(result.to_dict()["audio_path"], "/tmp/a.wav")
        self.assertEqual(result.to_dict()["mime_type"], "audio/wav")

    def test_runtime_options_defaults(self):
        options = VoiceRuntimeOptions()

        self.assertEqual(options.language, "zh")
        self.assertEqual(options.voice, "default")
        self.assertFalse(options.stream)


if __name__ == "__main__":
    unittest.main()
