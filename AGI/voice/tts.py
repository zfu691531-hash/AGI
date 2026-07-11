import subprocess
import time
from typing import Callable, Optional

from AGI.voice.contracts import TtsResult, VoiceRuntimeOptions


class PiperTtsProvider:
    provider_name = "piper"

    def __init__(
        self,
        binary_path: str,
        model_path: str,
        runner: Optional[Callable] = None,
        timeout_seconds: int = 120,
    ):
        self.binary_path = binary_path
        self.model_path = model_path
        self.runner = runner or subprocess.run
        self.timeout_seconds = timeout_seconds

    def synthesize(self, text: str, output_path: str, options: VoiceRuntimeOptions = None) -> TtsResult:
        options = options or VoiceRuntimeOptions()
        started = time.time()
        cmd = [
            self.binary_path,
            "--model",
            self.model_path,
            "--output_file",
            output_path,
        ]
        completed = self.runner(
            cmd,
            input=text,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError((completed.stderr or "TTS command failed").strip())
        return TtsResult(
            audio_path=output_path,
            mime_type="audio/wav",
            duration_ms=int((time.time() - started) * 1000),
            provider=self.provider_name,
            metadata={"voice": options.voice},
        )
