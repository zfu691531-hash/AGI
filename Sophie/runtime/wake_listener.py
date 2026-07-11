import re
import os
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable

from Sophie.services.request_orchestrator import SophieRequestOrchestrator
from Sophie.observability.runtime_monitor import runtime_monitor


class WakeState(str, Enum):
    LISTENING_WAKE = "listening_wake"
    AWAKE = "awake"
    LISTENING_COMMAND = "listening_command"
    PROCESSING = "processing"
    ERROR = "error"


@dataclass(frozen=True)
class WakeEvent:
    state: WakeState
    transcript: str
    command: str | None = None


class WakeListener:
    WAKE_PATTERN = re.compile(
        r"(?:嘿|嗨|hey)[\s，,。.!！?？]*(?:苏菲|sophie)[\s，,。.!！?？:：]*",
        re.I,
    )

    def __init__(
        self,
        command_sender: Callable[[str], object],
        window_activator: Callable[[], object],
        wake_notifier: Callable[[], object] | None = None,
    ):
        self.command_sender = command_sender
        self.window_activator = window_activator
        self.wake_notifier = wake_notifier or (lambda: None)
        self.state = WakeState.LISTENING_WAKE
        self._wake_buffer = ""

    def process_transcript(self, text: str) -> WakeEvent | None:
        transcript = (text or "").strip()
        if self.state is WakeState.LISTENING_WAKE:
            candidate = f"{self._wake_buffer}{transcript}"
            match = self.WAKE_PATTERN.search(candidate)
            if not match:
                self._wake_buffer = candidate[-24:]
                return None
            self._wake_buffer = ""
            self.window_activator()
            command = candidate[match.end() :].strip(" ，,。.!！?？:：")
            if not command:
                self.state = WakeState.LISTENING_COMMAND
                self.wake_notifier()
                return WakeEvent(WakeState.AWAKE, transcript)
            return self._send_command(transcript, command)

        if self.state is WakeState.LISTENING_COMMAND:
            command = transcript.strip(" ，,。.!！?？:：")
            if not command:
                return None
            return self._send_command(transcript, command)

        return None

    def reset(self) -> None:
        self.state = WakeState.LISTENING_WAKE
        self._wake_buffer = ""

    def _send_command(self, transcript: str, command: str) -> WakeEvent:
        self.state = WakeState.PROCESSING
        try:
            self.command_sender(command)
            return WakeEvent(WakeState.PROCESSING, transcript, command=command)
        except Exception:
            self.state = WakeState.ERROR
            raise
        finally:
            if self.state is not WakeState.ERROR:
                self.reset()


class FFmpegChunkRecorder:
    def __init__(
        self,
        binary_path: str = "ffmpeg",
        audio_device: str = "0",
        chunk_seconds: int = 3,
        runner: Callable[[list[str]], object] | None = None,
    ):
        self.binary_path = binary_path
        self.audio_device = audio_device
        self.chunk_seconds = max(1, int(chunk_seconds))
        self.runner = runner or self._run_process

    def record(self, output_path: Path) -> None:
        argv = [
            self.binary_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "avfoundation",
            "-i",
            f":{self.audio_device}",
            "-t",
            str(self.chunk_seconds),
            "-ar",
            "16000",
            "-ac",
            "1",
            "-y",
            str(output_path),
        ]
        self.runner(argv)

    @staticmethod
    def _run_process(argv: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(argv, check=True, capture_output=True, text=True)


class MacOSWindowActivator:
    def __init__(
        self,
        ui_url: str = "http://127.0.0.1:3020",
        runner: Callable[[list[str]], object] | None = None,
    ):
        self.ui_url = ui_url
        self.runner = runner or self._run_process

    def __call__(self) -> None:
        self.runner(["open", self.ui_url])

    @staticmethod
    def _run_process(argv: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(argv, check=True, capture_output=True, text=True)


class MacOSSpeaker:
    def __init__(self, runner: Callable[[list[str]], object] | None = None):
        self.runner = runner or self._run_process

    def __call__(self, text: str) -> None:
        if (text or "").strip():
            self.runner(["say", text.strip()])

    @staticmethod
    def _run_process(argv: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(argv, check=True, capture_output=True, text=True)


class LocalVoiceCommandHandler:
    def __init__(
        self,
        orchestrator: SophieRequestOrchestrator,
        speaker: Callable[[str], object],
        fallback_responder: Callable[[str], str],
    ):
        self.orchestrator = orchestrator
        self.speaker = speaker
        self.fallback_responder = fallback_responder

    def __call__(self, text: str) -> str:
        direct = self.orchestrator.handle(text, user_id="local-voice", session_uuid=None)
        answer = direct.answer if direct is not None else self.fallback_responder(text)
        self.speaker(answer)
        return answer


class WhisperWakeRuntime:
    def __init__(
        self,
        recorder: FFmpegChunkRecorder,
        asr_provider: object,
        listener: WakeListener,
        temp_dir: Path | None = None,
    ):
        self.recorder = recorder
        self.asr_provider = asr_provider
        self.listener = listener
        self.temp_dir = temp_dir or Path(tempfile.gettempdir()) / "sophie-voice"
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.last_transcript = ""

    def run_once(self) -> WakeEvent | None:
        audio_path = self.temp_dir / f"chunk-{uuid.uuid4().hex}.wav"
        try:
            self.recorder.record(audio_path)
            result = self.asr_provider.transcribe(str(audio_path))
            transcript = (getattr(result, "text", "") or "").strip()
            self.last_transcript = transcript
            if not transcript:
                return None
            return self.listener.process_transcript(transcript)
        finally:
            audio_path.unlink(missing_ok=True)

    def run_forever(self) -> None:
        print("Sophie 正在本地监听唤醒词：嘿，苏菲（按 Ctrl+C 停止）", flush=True)
        runtime_monitor.set_voice_listener(active=True, pid=os.getpid())
        try:
            while True:
                try:
                    event = self.run_once()
                    if self.last_transcript:
                        print(f"Sophie 听到：{self.last_transcript}", flush=True)
                    if event:
                        print(f"Sophie 状态：{event.state.value}，转写：{event.transcript}", flush=True)
                except KeyboardInterrupt:
                    print("\nSophie 已停止监听。", flush=True)
                    return
                except Exception as exc:
                    runtime_monitor.record(
                        "voice",
                        "listener.error",
                        status="error",
                        details={"error_type": type(exc).__name__},
                    )
                    print(f"Sophie 语音循环暂时失败：{exc}", flush=True)
                    time.sleep(1)
        finally:
            runtime_monitor.set_voice_listener(active=False)


def build_default_runtime() -> WhisperWakeRuntime:
    from AGI.config import agi_settings
    from AGI.providers.provider_factory import create_chat_provider
    from AGI.voice.asr import WhisperCppAsrProvider
    from Sophie.services.local_voice_responder import LocalChatAndNewsResponder

    if not agi_settings.voice_asr_binary_path or not agi_settings.voice_asr_model_path:
        raise RuntimeError(
            "请配置 AGI_VOICE_ASR_BINARY_PATH 和 AGI_VOICE_ASR_MODEL_PATH 后再启动语音监听。"
        )
    speaker = MacOSSpeaker()
    fallback = LocalChatAndNewsResponder(
        chat_provider=create_chat_provider("local", "qwen3:8b")
    )
    handler = LocalVoiceCommandHandler(
        orchestrator=SophieRequestOrchestrator(),
        speaker=speaker,
        fallback_responder=fallback,
    )
    listener = WakeListener(
        command_sender=handler,
        window_activator=MacOSWindowActivator(agi_settings.sophie_ui_url),
        wake_notifier=lambda: speaker("我在"),
    )
    return WhisperWakeRuntime(
        recorder=FFmpegChunkRecorder(
            binary_path=agi_settings.voice_ffmpeg_path,
            audio_device=agi_settings.voice_audio_device,
            chunk_seconds=agi_settings.voice_chunk_seconds,
        ),
        asr_provider=WhisperCppAsrProvider(
            binary_path=agi_settings.voice_asr_binary_path,
            model_path=agi_settings.voice_asr_model_path,
        ),
        listener=listener,
    )


def main() -> None:
    build_default_runtime().run_forever()


if __name__ == "__main__":
    main()
