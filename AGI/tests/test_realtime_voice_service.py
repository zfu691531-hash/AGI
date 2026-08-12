import json
import unittest

import jwt

from AGI.config import agi_settings
from AGI.services.realtime_voice_service import RealtimeVoiceService, RealtimeVoiceSessionRequest


class RealtimeVoiceServiceTest(unittest.TestCase):
    def test_creates_room_scoped_livekit_token_with_runtime_context(self):
        result = RealtimeVoiceService().create_session(
            RealtimeVoiceSessionRequest(
                user_id="local-user",
                session_uuid="session-1",
                agent_id="writing-agent",
                memory_mode="deep",
                voice_id="cosyvoice-default",
                desktop_control_enabled=True,
            )
        )

        payload = jwt.decode(
            result["token"],
            agi_settings.livekit_api_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )
        metadata = json.loads(payload["metadata"])

        self.assertEqual(result["transport"], "livekit-webrtc")
        self.assertFalse(result["microphone_active"])
        self.assertEqual(payload["video"]["room"], result["room_name"])
        self.assertTrue(payload["video"]["roomJoin"])
        self.assertEqual(metadata["session_uuid"], "session-1")
        self.assertEqual(metadata["agent_id"], "writing-agent")
        self.assertEqual(metadata["memory_mode"], "deep")
        self.assertEqual(metadata["input_type"], "realtime_voice")
        self.assertTrue(metadata["desktop_control_enabled"])
        self.assertTrue(result["desktop_control_enabled"])


if __name__ == "__main__":
    unittest.main()
