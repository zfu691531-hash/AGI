import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from AGI.config import agi_settings
from AGI.voice.asr import WhisperCppAsrProvider


class VoiceInputError(RuntimeError):
    pass


def discover_asr_assets() -> tuple[str, str]:
    binary = agi_settings.voice_asr_binary_path or shutil.which("whisper-cli") or shutil.which("whisper-cpp") or ""
    candidates = (
        agi_settings.voice_asr_model_path,
        str(Path.home() / ".cache" / "sophie" / "models" / "ggml-base.bin"),
    )
    model = next((item for item in candidates if item and Path(item).is_file()), "")
    return binary, model


@dataclass
class VoiceInputDraft:
    voice_input_id: str
    user_id: str
    language: str
    created_at: float
    expires_at: float
    status: str = "created"
    mime_type: str = ""
    duration_ms: int | None = None
    raw_transcript: str = ""
    refined_transcript: str = ""
    refinement_status: str = "not_requested"
    asr_provider: str = ""
    asr_duration_ms: int | None = None
    refinement_duration_ms: int | None = None
    was_edited: bool = False
    error_code: str | None = None
    error_message: str | None = None
    client_request_id: str | None = None
    sent_at: float | None = None
    audio_path: Path | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def public(self) -> dict[str, Any]:
        return {
            "voice_input_id": self.voice_input_id,
            "status": self.status,
            "language": self.language,
            "mime_type": self.mime_type,
            "duration_ms": self.duration_ms,
            "raw_transcript": self.raw_transcript,
            "refined_transcript": self.refined_transcript,
            "refinement_status": self.refinement_status,
            "asr_provider": self.asr_provider,
            "asr_duration_ms": self.asr_duration_ms,
            "refinement_duration_ms": self.refinement_duration_ms,
            "was_edited": self.was_edited,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "expires_at": self.expires_at,
        }


class LocalTranscriptRefiner:
    def __init__(self, provider=None):
        self.provider = provider

    def refine(self, text: str) -> str:
        from Sophie.security.local_gate import LocalSafetyGate

        # Authentication material stays entirely local. Refinement is optional,
        # so preserving the original transcript is safer than exposing it to a
        # model or accidentally changing a credential.
        if LocalSafetyGate().inspect(text).sensitive_fields:
            return text
        provider = self.provider
        if provider is None:
            from AGI.providers.provider_factory import create_chat_provider

            provider = create_chat_provider("deepseek")
        answer = provider.chat(
            [
                {
                    "role": "system",
                    "content": (
                        "你只负责轻度整理中文语音转写：删除明显的嗯、啊等填充词，合并口吃式重复并补标点。"
                        "绝不改变含义、数字、姓名、专有名词、路径、URL、代码或命令。只输出整理后的文字。"
                    ),
                },
                {"role": "user", "content": text},
            ],
            temperature=0,
        )
        refined = (answer or "").strip().strip("`").strip()
        if not refined or len(refined) > len(text) * 2 + 80:
            raise VoiceInputError("voice_refinement_invalid")
        return refined


class VoiceInputService:
    _extension_by_mime = {
        "audio/webm": ".webm",
        "audio/ogg": ".ogg",
        "audio/mp4": ".m4a",
        "audio/mpeg": ".mp3",
        "audio/wav": ".wav",
        "audio/x-wav": ".wav",
    }

    def __init__(
        self,
        root: Path | None = None,
        refiner: LocalTranscriptRefiner | None = None,
        clock: Callable[[], float] = time.time,
        asr_factory: Callable[..., Any] = WhisperCppAsrProvider,
    ):
        self.root = root or Path(tempfile.gettempdir()) / "sophie-voice-inputs"
        self.root.mkdir(parents=True, exist_ok=True)
        self.refiner = refiner or LocalTranscriptRefiner()
        self.clock = clock
        self.asr_factory = asr_factory
        self._drafts: dict[str, VoiceInputDraft] = {}
        self._lock = threading.RLock()

    def create(self, user_id: str, language: str = "zh") -> dict:
        self.cleanup_expired()
        now = self.clock()
        draft = VoiceInputDraft(
            voice_input_id=uuid.uuid4().hex,
            user_id=user_id,
            language=language,
            created_at=now,
            expires_at=now + agi_settings.voice_input_ttl_seconds,
        )
        with self._lock:
            self._drafts[draft.voice_input_id] = draft
        return draft.public()

    def upload(self, user_id: str, voice_input_id: str, content: bytes, mime_type: str, duration_ms: int | None) -> dict:
        draft = self._owned(user_id, voice_input_id)
        if draft.status in {"cancelled", "sent"}:
            raise VoiceInputError("voice_input_not_editable")
        if not content:
            raise VoiceInputError("voice_audio_empty")
        if len(content) > agi_settings.voice_input_max_bytes:
            raise VoiceInputError("voice_audio_too_large")
        if duration_ms is not None and duration_ms > agi_settings.voice_input_max_seconds * 1000 + 1000:
            raise VoiceInputError("voice_audio_too_long")
        normalized_mime = (mime_type or "").split(";", 1)[0].lower()
        extension = self._extension_by_mime.get(normalized_mime)
        if extension is None:
            raise VoiceInputError("voice_audio_type_unsupported")
        directory = self.root / draft.user_id / draft.voice_input_id
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"recording{extension}"
        path.write_bytes(content)
        draft.audio_path = path
        draft.mime_type = normalized_mime
        draft.duration_ms = duration_ms
        draft.status = "uploaded"
        draft.error_code = None
        draft.error_message = None
        draft.expires_at = self.clock() + agi_settings.voice_input_ttl_seconds
        return draft.public()

    def transcribe(self, user_id: str, voice_input_id: str, refine: bool = True) -> dict:
        draft = self._owned(user_id, voice_input_id)
        if draft.audio_path is None or not draft.audio_path.is_file():
            raise VoiceInputError("voice_audio_missing")
        draft.cancel_event.clear()
        draft.status = "transcribing"
        draft.error_code = None
        draft.error_message = None
        try:
            normalized = draft.audio_path.parent / "normalized.wav"
            self._run_command(
                draft,
                [
                    agi_settings.voice_ffmpeg_path or "ffmpeg", "-y", "-i", str(draft.audio_path),
                    "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(normalized),
                ],
                timeout=60,
            )
            binary, model = discover_asr_assets()
            if not binary or not model:
                raise VoiceInputError("voice_asr_not_configured")
            provider = self.asr_factory(
                binary_path=binary,
                model_path=model,
                runner=lambda cmd, **kwargs: self._run_command(
                    draft, cmd, timeout=float(kwargs.get("timeout", 120)),
                ),
            )
            result = provider.transcribe(str(normalized))
            draft.raw_transcript = result.text.strip()
            draft.refined_transcript = draft.raw_transcript
            draft.asr_provider = result.provider
            draft.asr_duration_ms = result.duration_ms
            if not draft.raw_transcript:
                raise VoiceInputError("voice_transcript_empty")
            if refine and agi_settings.voice_refinement_enabled:
                draft.status = "refining"
                refine_started = self.clock()
                try:
                    draft.refined_transcript = self.refiner.refine(draft.raw_transcript)
                    draft.refinement_status = "success"
                except Exception as exc:
                    draft.refined_transcript = draft.raw_transcript
                    draft.refinement_status = "unavailable"
                    draft.error_message = str(exc)
                draft.refinement_duration_ms = int((self.clock() - refine_started) * 1000)
            else:
                draft.refinement_status = "skipped"
            if draft.cancel_event.is_set():
                raise VoiceInputError("voice_cancelled")
            draft.status = "ready"
            draft.expires_at = self.clock() + agi_settings.voice_input_ttl_seconds
            return draft.public()
        except VoiceInputError as exc:
            draft.status = "cancelled" if str(exc) == "voice_cancelled" else "failed"
            draft.error_code = str(exc)
            draft.error_message = str(exc)
            if draft.status == "cancelled":
                self._delete_audio(draft)
            raise
        except Exception as exc:
            draft.status = "failed"
            draft.error_code = "voice_transcription_failed"
            draft.error_message = str(exc)
            raise VoiceInputError("voice_transcription_failed") from exc

    def update_transcript(self, user_id: str, voice_input_id: str, text: str) -> dict:
        draft = self._owned(user_id, voice_input_id)
        if draft.status not in {"ready", "failed"}:
            raise VoiceInputError("voice_input_not_editable")
        value = text.strip()
        if not value:
            raise VoiceInputError("voice_transcript_empty")
        draft.refined_transcript = value
        draft.was_edited = value != draft.raw_transcript
        draft.status = "ready"
        draft.expires_at = self.clock() + agi_settings.voice_input_ttl_seconds
        return draft.public()

    def prepare_send(self, user_id: str, voice_input_id: str, client_request_id: str, text: str) -> dict:
        draft = self._owned(user_id, voice_input_id)
        if draft.status == "sent" and draft.client_request_id == client_request_id:
            return self.trace(draft)
        if draft.status != "ready":
            raise VoiceInputError("voice_input_not_ready")
        value = text.strip()
        if not value:
            raise VoiceInputError("voice_transcript_empty")
        draft.refined_transcript = value
        draft.was_edited = value != draft.raw_transcript
        draft.status = "sent"
        draft.client_request_id = client_request_id
        draft.sent_at = self.clock()
        draft.expires_at = self.clock() + agi_settings.voice_input_ttl_seconds
        self._delete_audio(draft)
        return self.trace(draft)

    def cancel(self, user_id: str, voice_input_id: str) -> dict:
        draft = self._owned(user_id, voice_input_id)
        draft.cancel_event.set()
        if draft.status != "sent":
            draft.status = "cancelled"
            draft.error_code = "voice_cancelled"
            self._delete_audio(draft)
        return draft.public()

    def get(self, user_id: str, voice_input_id: str) -> dict:
        return self._owned(user_id, voice_input_id).public()

    def cleanup_expired(self) -> int:
        now = self.clock()
        with self._lock:
            expired = [key for key, draft in self._drafts.items() if draft.expires_at <= now]
            for key in expired:
                draft = self._drafts.pop(key)
                draft.cancel_event.set()
                self._delete_audio(draft)
        return len(expired)

    @staticmethod
    def trace(draft: VoiceInputDraft) -> dict:
        return {
            "type": "voice_transcript",
            "voice_input_id": draft.voice_input_id,
            "recording_duration_ms": draft.duration_ms,
            "asr_provider": draft.asr_provider,
            "asr_duration_ms": draft.asr_duration_ms,
            "refinement_status": draft.refinement_status,
            "refinement_duration_ms": draft.refinement_duration_ms,
            "was_edited": draft.was_edited,
        }

    def _owned(self, user_id: str, voice_input_id: str) -> VoiceInputDraft:
        self.cleanup_expired()
        with self._lock:
            draft = self._drafts.get(voice_input_id)
        if draft is None or draft.user_id != user_id:
            raise VoiceInputError("voice_input_not_found")
        return draft

    @staticmethod
    def _delete_audio(draft: VoiceInputDraft) -> None:
        if draft.audio_path is None:
            return
        directory = draft.audio_path.parent
        shutil.rmtree(directory, ignore_errors=True)
        draft.audio_path = None

    @staticmethod
    def _run_command(draft: VoiceInputDraft, cmd: list[str], timeout: float, **_: Any) -> subprocess.CompletedProcess:
        started = time.monotonic()
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        while process.poll() is None:
            if draft.cancel_event.wait(0.05):
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                raise VoiceInputError("voice_cancelled")
            if time.monotonic() - started > timeout:
                process.kill()
                raise VoiceInputError("voice_processing_timeout")
        stdout, stderr = process.communicate()
        return subprocess.CompletedProcess(cmd, process.returncode, stdout, stderr)


voice_input_service = VoiceInputService()
