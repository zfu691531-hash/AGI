import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.dependencies import get_sophie_local_user_id
from AGI.api.router import router as agi_router
from Sophie.api.router import router as sophie_router


class _Session:
    session_uuid = "session-1"

    def to_dict(self):
        return {"session_uuid": self.session_uuid, "title": "Agent 会话"}


class SophieLocalIdentityTest(unittest.TestCase):
    def build_client(self):
        app = FastAPI()
        app.include_router(agi_router)
        app.include_router(sophie_router)
        return TestClient(app)

    def test_local_identity_is_server_owned(self):
        self.assertEqual(get_sophie_local_user_id(), "sophie-local-user")

    def test_sessions_endpoint_does_not_require_bearer_token(self):
        with patch("AGI.api.router.AGISessionService.list_sessions", return_value=[]) as list_sessions:
            response = self.build_client().get(
                "/agi/sessions",
                headers={"X-Sophie-User": "attacker"},
            )

        self.assertEqual(response.status_code, 200)
        list_sessions.assert_called_once_with(
            user_id="sophie-local-user",
            limit=30,
            offset=0,
        )

    def test_sessions_include_the_server_bound_agent_scope(self):
        scope = type("Scope", (), {"agent_id": "writing-agent"})()
        with patch("AGI.api.router.AGISessionService.list_sessions", return_value=[_Session()]), patch(
            "AGI.api.router.AGIMemorySessionScope.find_one_by", return_value=scope
        ) as find_scope:
            response = self.build_client().get("/agi/sessions")

        self.assertEqual(response.json()["data"][0]["agent_id"], "writing-agent")
        find_scope.assert_called_once_with(user_id="sophie-local-user", session_uuid="session-1")

    def test_sophie_diagnostics_does_not_require_bearer_token(self):
        response = self.build_client().get("/sophie/diagnostics")

        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
