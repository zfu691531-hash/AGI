import subprocess
import unittest

from AGI.voice.contracts import VoiceRuntimeOptions
from AGI.voice.tts import PiperTtsProvider


class FakeRunner:
    def __init__(self, returncode=0, stderr=""):
        self.calls = []
        self.returncode = returncode
        self.stderr = stderr

    def __call__(self, cmd, input, capture_output, text, timeout, check):
        self.calls.append((cmd, input))
        return subprocess.CompletedProcess(cmd, self.returncode, "", self.stderr)


class PiperTtsProviderTest(unittest.TestCase):
    def test_synthesizes_text_to_output_path(self):
        runner = FakeRunner()
        provider = PiperTtsProvider(binary_path="/opt/piper", model_path="/models/zh.onnx", runner=runner)

        result = provider.synthesize("你好", "/tmp/out.wav", VoiceRuntimeOptions(voice="zh_female"))

        self.assertEqual(result.audio_path, "/tmp/out.wav")
        self.assertEqual(result.mime_type, "audio/wav")
        self.assertEqual(result.provider, "piper")
        self.assertEqual(runner.calls[0][1], "你好")

    def test_raises_runtime_error_when_tts_fails(self):
        provider = PiperTtsProvider(
            binary_path="/opt/piper",
            model_path="/models/zh.onnx",
            runner=FakeRunner(returncode=1, stderr="voice missing"),
        )

        with self.assertRaisesRegex(RuntimeError, "voice missing"):
            provider.synthesize("你好", "/tmp/out.wav")


if __name__ == "__main__":
    unittest.main()
