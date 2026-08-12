from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import timedelta

from livekit import api

from AGI.config import agi_settings


@dataclass(frozen=True)
class RealtimeVoiceSessionRequest:
    user_id: str
    session_uuid: str | None = None
    agent_id: str | None = None
    memory_mode: str = "auto"
    voice_id: str = "kokoro-qinglan"
    desktop_control_enabled: bool = False


class RealtimeVoiceService:
    """Issues short-lived, room-scoped credentials for an explicitly opened call."""

    def create_session(self, request: RealtimeVoiceSessionRequest) -> dict:
        room_name = f"sophie-voice-{uuid.uuid4().hex}"
        participant_identity = f"sophie-user-{request.user_id}-{uuid.uuid4().hex[:8]}"
        metadata = {
            "user_id": request.user_id,
            "session_uuid": request.session_uuid,
            "agent_id": request.agent_id,
            "memory_mode": request.memory_mode,
            "voice_id": request.voice_id,
            "input_type": "realtime_voice",
            "desktop_control_enabled": request.desktop_control_enabled,
        }
        token = (
            api.AccessToken(agi_settings.livekit_api_key, agi_settings.livekit_api_secret)
            .with_identity(participant_identity)
            .with_name("Sophie 本机用户")
            .with_metadata(json.dumps(metadata, ensure_ascii=False))
            .with_ttl(timedelta(seconds=agi_settings.livekit_session_ttl_seconds))
            .with_room_config(
                api.RoomConfiguration(
                    agents=[
                        api.RoomAgentDispatch(
                            agent_name=agi_settings.livekit_agent_name,
                            metadata=json.dumps(metadata, ensure_ascii=False),
                        )
                    ]
                )
            )
            .with_grants(api.VideoGrants(room_join=True, room=room_name, can_publish=True, can_subscribe=True))
            .to_jwt()
        )
        return {
            "url": agi_settings.livekit_url,
            "token": token,
            "room_name": room_name,
            "participant_identity": participant_identity,
            "agent_name": agi_settings.livekit_agent_name,
            "expires_at": int(time.time()) + agi_settings.livekit_session_ttl_seconds,
            "transport": "livekit-webrtc",
            "microphone_active": False,
            "desktop_control_enabled": request.desktop_control_enabled,
        }


realtime_voice_service = RealtimeVoiceService()
