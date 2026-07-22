import unittest
from unittest.mock import patch

from AGI.services.neural_tts_service import NeuralTtsError, NeuralTtsService


class NeuralTtsServiceTest(unittest.TestCase):
    def test_exposes_fast_and_expressive_open_source_profiles(self):
        voices = NeuralTtsService.voices()

        self.assertEqual(
            [voice["id"] for voice in voices],
            [
                "kokoro-xiaobei", "kokoro-xiaoni", "kokoro-xiaoxiao", "kokoro-xiaoyi",
                "kokoro-yunjian", "kokoro-yunxi", "kokoro-yunxia", "kokoro-yunyang",
                "kokoro-qinglan", "kokoro-nuanju", "kokoro-songmo", "kokoro-chenxing",
                "cosyvoice-warm", "cosyvoice-narrator",
            ],
        )
        self.assertTrue(all(voice["language"] in {"普通话", "多语言"} for voice in voices))

    def test_rejects_system_or_unknown_voice_before_starting_worker(self):
        with self.assertRaisesRegex(NeuralTtsError, "unsupported_natural_voice"):
            NeuralTtsService().synthesize("你好", "Tingting")

    def test_warmup_preloads_selected_fast_worker(self):
        service = NeuralTtsService()
        with patch.object(service, "_start") as start:
            service.warmup("kokoro-xiaobei")
        start.assert_called_once_with("kokoro")


if __name__ == "__main__":
    unittest.main()
