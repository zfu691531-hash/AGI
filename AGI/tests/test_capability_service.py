import unittest
from unittest.mock import patch

from AGI.config import agi_settings
from AGI.services.capability_service import build_capabilities


class CapabilityServiceTest(unittest.TestCase):
    def test_reports_sophie_desktop_weather_and_local_chat(self):
        data = build_capabilities()

        self.assertTrue(data["desktop"]["enabled"])
        self.assertTrue(data["weather"]["enabled"])
        self.assertEqual(data["chat"]["provider"], "ollama")
        self.assertEqual(data["chat"]["model"], "qwen3:8b")

    def test_macos_voice_is_ready_with_whisper_and_system_say(self):
        with patch.multiple(
            agi_settings,
            voice_asr_binary_path="/opt/homebrew/bin/whisper-cli",
            voice_asr_model_path="/models/ggml-base.bin",
            voice_tts_binary_path="",
            voice_tts_model_path="",
        ), patch("AGI.services.capability_service.sys.platform", "darwin"):
            data = build_capabilities()

        self.assertTrue(data["voice"]["enabled"])
        self.assertEqual(data["voice"]["provider"], "whisper.cpp/macos-say")


if __name__ == "__main__":
    unittest.main()
