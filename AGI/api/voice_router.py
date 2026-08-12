from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from AGI.api.dependencies import get_current_user_id, get_sophie_local_user_id
from AGI.config import agi_settings
from AGI.services.voice_service import AGIVoiceService
from AGI.voice.asr import WhisperCppAsrProvider
from AGI.voice.tts import PiperTtsProvider
from AGI.services.voice_input_service import VoiceInputError, voice_input_service
from AGI.services.voice_playback_service import voice_playback_service
from AGI.services.neural_tts_service import NeuralTtsError, neural_tts_service
from AGI.services.realtime_voice_service import (
    RealtimeVoiceSessionRequest,
    realtime_voice_service,
)

router = APIRouter(prefix="/voice", tags=["AGI Voice"])


class VoiceTranscribeRequest(BaseModel):
    audio_path: str = Field(..., min_length=1)
    language: str = "zh"


class VoiceSynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1)
    output_path: str = Field(..., min_length=1)
    voice: str = "default"


class VoiceInputCreateRequest(BaseModel):
    language: str = Field(default="zh", min_length=2, max_length=12)


class VoiceTranscriptUpdateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)


class VoiceTranscribeDraftRequest(BaseModel):
    refine: bool = True


class NeuralVoiceSynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=600)
    voice: str = Field(default="Vivian", min_length=1, max_length=40)
    instruct: str | None = Field(default=None, max_length=300)


class RealtimeVoiceSessionCreateRequest(BaseModel):
    session_uuid: str | None = Field(default=None, max_length=64)
    agent_id: str | None = Field(default=None, max_length=64)
    memory_mode: str = Field(default="auto", pattern="^(auto|quick|deep)$")
    voice_id: str = Field(default="kokoro-qinglan", min_length=1, max_length=80)
    desktop_control_enabled: bool = False


def get_voice_service() -> AGIVoiceService:
    if not all(
        [
            agi_settings.voice_asr_binary_path,
            agi_settings.voice_asr_model_path,
            agi_settings.voice_tts_binary_path,
            agi_settings.voice_tts_model_path,
        ]
    ):
        raise HTTPException(status_code=503, detail="Voice runtime is not configured")
    return AGIVoiceService(
        asr_provider=WhisperCppAsrProvider(
            binary_path=agi_settings.voice_asr_binary_path,
            model_path=agi_settings.voice_asr_model_path,
        ),
        tts_provider=PiperTtsProvider(
            binary_path=agi_settings.voice_tts_binary_path,
            model_path=agi_settings.voice_tts_model_path,
        ),
    )


def _voice_error(exc: VoiceInputError) -> HTTPException:
    code = str(exc)
    status = 404 if code == "voice_input_not_found" else 422
    return HTTPException(status_code=status, detail=code)


@router.post("/inputs")
def create_voice_input(
    req: VoiceInputCreateRequest,
    user_id: str = Depends(get_sophie_local_user_id),
):
    return {"data": voice_input_service.create(user_id, req.language)}


@router.post("/inputs/{voice_input_id}/audio")
async def upload_voice_input_audio(
    voice_input_id: str,
    audio: UploadFile = File(...),
    duration_ms: int | None = Form(None),
    user_id: str = Depends(get_sophie_local_user_id),
):
    try:
        content = await audio.read(agi_settings.voice_input_max_bytes + 1)
        return {
            "data": voice_input_service.upload(
                user_id,
                voice_input_id,
                content,
                audio.content_type or "application/octet-stream",
                duration_ms,
            )
        }
    except VoiceInputError as exc:
        raise _voice_error(exc) from exc
    finally:
        await audio.close()


@router.post("/inputs/{voice_input_id}/transcribe")
def transcribe_voice_input(
    voice_input_id: str,
    req: VoiceTranscribeDraftRequest,
    user_id: str = Depends(get_sophie_local_user_id),
):
    try:
        return {"data": voice_input_service.transcribe(user_id, voice_input_id, req.refine)}
    except VoiceInputError as exc:
        raise _voice_error(exc) from exc


@router.patch("/inputs/{voice_input_id}/transcript")
def update_voice_input_transcript(
    voice_input_id: str,
    req: VoiceTranscriptUpdateRequest,
    user_id: str = Depends(get_sophie_local_user_id),
):
    try:
        return {"data": voice_input_service.update_transcript(user_id, voice_input_id, req.text)}
    except VoiceInputError as exc:
        raise _voice_error(exc) from exc


@router.post("/inputs/{voice_input_id}/cancel")
def cancel_voice_input(
    voice_input_id: str,
    user_id: str = Depends(get_sophie_local_user_id),
):
    try:
        return {"data": voice_input_service.cancel(user_id, voice_input_id)}
    except VoiceInputError as exc:
        raise _voice_error(exc) from exc


@router.get("/inputs/{voice_input_id}")
def get_voice_input(
    voice_input_id: str,
    user_id: str = Depends(get_sophie_local_user_id),
):
    try:
        return {"data": voice_input_service.get(user_id, voice_input_id)}
    except VoiceInputError as exc:
        raise _voice_error(exc) from exc


@router.post("/playback/{playback_id}/stop")
def stop_voice_playback(
    playback_id: str,
    user_id: str = Depends(get_sophie_local_user_id),
):
    return {"data": {"playback_id": playback_id, "stopped": voice_playback_service.stop(playback_id)}}


@router.get("/neural/voices")
def list_neural_voices(user_id: str = Depends(get_sophie_local_user_id)):
    return {"data": {"voices": neural_tts_service.voices(), **neural_tts_service.status()}}


@router.post("/realtime/sessions")
def create_realtime_voice_session(
    req: RealtimeVoiceSessionCreateRequest,
    user_id: str = Depends(get_sophie_local_user_id),
):
    return {
        "data": realtime_voice_service.create_session(
            RealtimeVoiceSessionRequest(
                user_id=user_id,
                session_uuid=req.session_uuid,
                agent_id=req.agent_id,
                memory_mode=req.memory_mode,
                voice_id=req.voice_id,
                desktop_control_enabled=req.desktop_control_enabled,
            )
        )
    }


@router.post("/neural/synthesize")
def synthesize_neural_voice(
    req: NeuralVoiceSynthesizeRequest,
    user_id: str = Depends(get_sophie_local_user_id),
):
    try:
        result = neural_tts_service.synthesize(req.text, req.voice, req.instruct)
    except NeuralTtsError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return Response(
        content=result["audio"],
        media_type="audio/wav",
        headers={
            "X-Sophie-Voice-Provider": result["provider"],
            "X-Sophie-Voice": result["voice"],
            "X-Sophie-Generation-Ms": str(result["generation_ms"]),
            "X-Sophie-Audio-Duration-Ms": str(result["duration_ms"]),
        },
    )


@router.get("/health")
def voice_health(user_id: str = Depends(get_current_user_id)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"status": "ok", "module": "AGI Voice"}


@router.post("/transcribe")
def transcribe_audio(
    req: VoiceTranscribeRequest,
    user_id: str = Depends(get_current_user_id),
    service: AGIVoiceService = Depends(get_voice_service),
):
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"data": service.transcribe(audio_path=req.audio_path, language=req.language)}


@router.post("/synthesize")
def synthesize_text(
    req: VoiceSynthesizeRequest,
    user_id: str = Depends(get_current_user_id),
    service: AGIVoiceService = Depends(get_voice_service),
):
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {"data": service.synthesize(text=req.text, output_path=req.output_path, voice=req.voice)}
