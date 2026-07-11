from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from AGI.api.dependencies import get_current_user_id
from AGI.config import agi_settings
from AGI.services.voice_service import AGIVoiceService
from AGI.voice.asr import WhisperCppAsrProvider
from AGI.voice.tts import PiperTtsProvider

router = APIRouter(prefix="/voice", tags=["AGI Voice"])


class VoiceTranscribeRequest(BaseModel):
    audio_path: str = Field(..., min_length=1)
    language: str = "zh"


class VoiceSynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1)
    output_path: str = Field(..., min_length=1)
    voice: str = "default"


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
