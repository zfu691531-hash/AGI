import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.dependencies import get_current_user_id
from AGI.api.router import router


class CapabilitiesApiTest(unittest.TestCase):
    def build_client(self):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_current_user_id] = lambda: "u1"
        return TestClient(app)

    def test_capabilities_endpoint_reports_feature_readiness(self):
        client = self.build_client()

        response = client.get("/agi/capabilities")

        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertIn("drawing", data)
        self.assertIn("voice", data)
        self.assertIn("realtime_voice", data)
        self.assertIn("documents", data)
        self.assertIn("knowledge", data)
        self.assertIn("memory", data)
        self.assertIn("hermes_desktop", data)
        self.assertIn("dependencies", data)
        self.assertIsInstance(data["voice"]["enabled"], bool)
        if data["voice"]["enabled"]:
            self.assertEqual(data["voice"]["provider"], "whisper.cpp/macos-say")
        else:
            self.assertTrue(data["voice"]["reason"])
        self.assertIn("docx", data["documents"]["parsers"])
        self.assertIsInstance(data["dependencies"]["mysql"]["ready"], bool)


if __name__ == "__main__":
    unittest.main()
