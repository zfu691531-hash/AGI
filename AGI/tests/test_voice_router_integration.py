import unittest

from AGI.api.router import router


class VoiceRouterIntegrationTest(unittest.TestCase):
    def test_main_agi_router_includes_voice_health_route(self):
        paths = {route.path for route in router.routes}

        self.assertIn("/agi/voice/health", paths)
        self.assertIn("/agi/voice/inputs", paths)
        self.assertIn("/agi/voice/inputs/{voice_input_id}/audio", paths)
        self.assertIn("/agi/voice/inputs/{voice_input_id}/transcribe", paths)
        self.assertIn("/agi/voice/playback/{playback_id}/stop", paths)
        self.assertIn("/agi/voice/neural/voices", paths)
        self.assertIn("/agi/voice/neural/synthesize", paths)
        self.assertIn("/agi/voice/realtime/sessions", paths)


if __name__ == "__main__":
    unittest.main()
