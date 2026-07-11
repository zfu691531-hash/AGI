import subprocess
import unittest

from AGI.voice.asr import WhisperCppAsrProvider
from AGI.voice.contracts import VoiceRuntimeOptions


class FakeRunner:
    def __init__(self, stdout="打开浏览器\n", returncode=0, stderr=""):
        self.calls = []
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr

    def __call__(self, cmd, capture_output, text, timeout, check):
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, self.returncode, self.stdout, self.stderr)


class WhisperCppAsrProviderTest(unittest.TestCase):
    def test_transcribes_audio_file_with_injected_runner(self):
        runner = FakeRunner()
        provider = WhisperCppAsrProvider(binary_path="/opt/whisper-cli", model_path="/models/ggml.bin", runner=runner)

        result = provider.transcribe("/tmp/input.wav", VoiceRuntimeOptions(language="zh"))

        self.assertEqual(result.text, "打开浏览器")
        self.assertEqual(result.language, "zh")
        self.assertEqual(result.provider, "whisper.cpp")
        self.assertIn("/opt/whisper-cli", runner.calls[0])
        self.assertIn("/models/ggml.bin", runner.calls[0])

    def test_raises_runtime_error_when_binary_fails(self):
        provider = WhisperCppAsrProvider(
            binary_path="/opt/whisper-cli",
            model_path="/models/ggml.bin",
            runner=FakeRunner(returncode=1, stderr="model missing"),
        )

        with self.assertRaisesRegex(RuntimeError, "model missing"):
            provider.transcribe("/tmp/input.wav")


if __name__ == "__main__":
    unittest.main()
