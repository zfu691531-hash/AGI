import subprocess
import time
from typing import Callable, Optional

from AGI.voice.contracts import AsrResult, VoiceRuntimeOptions


class WhisperCppAsrProvider:
    provider_name = "whisper.cpp"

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

    def transcribe(self, audio_path: str, options: VoiceRuntimeOptions = None) -> AsrResult:
        options = options or VoiceRuntimeOptions()
        started = time.time()
        cmd = [
            self.binary_path,
            "-m",
            self.model_path,
            "-f",
            audio_path,
            "-l",
            options.language,
            "-nt",
        ]
        completed = self.runner(
            cmd,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError((completed.stderr or "ASR command failed").strip())
        return AsrResult(
            text=(completed.stdout or "").strip(),
            language=options.language,
            duration_ms=int((time.time() - started) * 1000),
            provider=self.provider_name,
            metadata={"audio_path": audio_path},
        )
