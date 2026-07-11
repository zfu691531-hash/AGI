import unittest

from AGI.api.router import router


class VoiceRouterIntegrationTest(unittest.TestCase):
    def test_main_agi_router_includes_voice_health_route(self):
        paths = {route.path for route in router.routes}

        self.assertIn("/agi/voice/health", paths)


if __name__ == "__main__":
    unittest.main()
