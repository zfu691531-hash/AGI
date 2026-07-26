import unittest
from unittest.mock import patch

from AGI.config import agi_settings
from AGI.services.capability_service import build_capabilities


class CapabilityServiceTest(unittest.TestCase):
    def test_reports_sophie_desktop_weather_and_cloud_first_chat(self):
        data = build_capabilities()

        self.assertTrue(data["desktop"]["enabled"])
        self.assertTrue(data["weather"]["enabled"])
        self.assertEqual(data["chat"]["provider"], "deepseek/qwen")
        self.assertEqual(data["chat"]["model"], "cloud-auto")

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

    def test_realtime_voice_reports_assets_independently_from_recording_asr(self):
        with patch("AGI.services.capability_service._module_available", return_value=True), patch(
            "AGI.services.capability_service._streaming_asr_assets_ready", return_value=True
        ), patch("AGI.services.capability_service.Path.is_file", return_value=True):
            data = build_capabilities()

        self.assertTrue(data["realtime_voice"]["enabled"])
        self.assertEqual(data["realtime_voice"]["provider"], "livekit/sherpa-onnx/kokoro")


if __name__ == "__main__":
    unittest.main()
