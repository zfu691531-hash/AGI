import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.dependencies import get_current_user_id
from Sophie.api.router import _database_is_ready, router


class FakeChatService:
    def chat(self, user_id, req):
        return {
            "session_uuid": req.session_uuid or "s1",
            "answer": f"收到：{req.message}",
            "message_uuid": "m1",
            "sources": [],
            "skill_runs": [],
        }


class SophieApiTest(unittest.TestCase):
    def build_client(self):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_current_user_id] = lambda: "u1"
        return TestClient(app)

    def test_health_uses_sophie_product_name(self):
        with patch("Sophie.api.router._database_is_ready", return_value=True):
            response = self.build_client().get("/sophie/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "module": "Sophie"})

    def test_health_reports_database_not_ready(self):
        with patch("Sophie.api.router._database_is_ready", return_value=False):
            response = self.build_client().get("/sophie/health")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"status": "unavailable", "module": "Sophie", "dependency": "mysql"},
        )

    def test_database_health_checks_auth_and_agi_databases(self):
        class ReadyConnection:
            def execute(self, *_args, **_kwargs):
                return [{"ready": 1}]

        with patch("Sophie.api.router.ConnectionManager.get", return_value=ReadyConnection()) as get:
            self.assertTrue(_database_is_ready())

        self.assertEqual([call.args[0] for call in get.call_args_list], ["agi", "base_module"])

    def test_database_health_reconnects_missing_auth_database(self):
        class ReadyConnection:
            def execute(self, *_args, **_kwargs):
                return [{"ready": 1}]

        ready = ReadyConnection()
        calls = []

        def get(key):
            calls.append(key)
            if key == "base_module":
                raise ValueError("missing")
            return ready

        with (
            patch("Sophie.api.router.ConnectionManager.get", side_effect=get),
            patch("Base.Repository.register.register_base_module_connection", return_value=ready) as reconnect,
        ):
            self.assertTrue(_database_is_ready())

        reconnect.assert_called_once_with()

    def test_command_endpoint_delegates_to_unified_chat_service(self):
        with patch("Sophie.api.router.AGIChatService", return_value=FakeChatService()):
            response = self.build_client().post(
                "/sophie/commands",
                json={"text": "打开微信", "session_uuid": "s1"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["answer"], "收到：打开微信")

    def test_wake_endpoint_returns_awake_state(self):
        response = self.build_client().post("/sophie/wake")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["state"], "awake")

    def test_diagnostics_exposes_runtime_status_and_recent_events(self):
        response = self.build_client().get("/sophie/diagnostics")

        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertIn("voice_listener", data["status"])
        self.assertFalse(data["status"]["voice_listener"]["active"])
        self.assertIsInstance(data["events"], list)

    def test_hermes_runtime_status_is_disabled_without_configuration(self):
        with patch("Sophie.api.router.create_hermes_runtime_from_environment", return_value=None):
            response = self.build_client().get("/sophie/runtime/hermes")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["mode"], "disabled")
        self.assertFalse(response.json()["data"]["capabilities"]["available"])

    def test_hermes_runtime_status_never_returns_configuration_or_credentials(self):
        class Runtime:
            config = type("Config", (), {"mode": "shadow"})()

            @staticmethod
            def inspect():
                from Sophie.contracts import RuntimeCapabilities

                return RuntimeCapabilities(
                    runtime_id="hermes-agent",
                    available=True,
                    streaming=True,
                    cancellation=True,
                    approval=True,
                    status="ready",
                )

            @staticmethod
            def close():
                return None

        with patch("Sophie.api.router.create_hermes_runtime_from_environment", return_value=Runtime()):
            response = self.build_client().get("/sophie/runtime/hermes")

        self.assertEqual(response.status_code, 200)
        payload = response.json()["data"]
        self.assertEqual(payload["mode"], "shadow")
        self.assertEqual(payload["capabilities"]["status"], "ready")
        self.assertNotIn("api_key", str(payload))
        self.assertNotIn("base_url", str(payload))


if __name__ == "__main__":
    unittest.main()
