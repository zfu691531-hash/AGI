import unittest
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.dependencies import get_sophie_local_user_id
from Sophie.api.router import get_sophie_settings_service, router
from Sophie.settings.schemas import SophieSettings, SophieSettingsRead
from Sophie.settings.service import SettingsStoreError


def settings_read(answer_density="balanced", source="fallback"):
    return SophieSettingsRead(settings=SophieSettings(answer_density=answer_density), source=source, capabilities={})


class SophieSettingsApiTest(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router)
        self.service = Mock()
        app.dependency_overrides[get_sophie_local_user_id] = lambda: "sophie-local-user"
        app.dependency_overrides[get_sophie_settings_service] = lambda: self.service
        self.client = TestClient(app)

    def test_get_settings_uses_server_owned_identity(self):
        self.service.get.return_value = settings_read()

        response = self.client.get("/sophie/settings")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["source"], "fallback")
        self.service.get.assert_called_once_with("sophie-local-user")

    def test_put_settings_persists_valid_patch(self):
        self.service.update_partial.return_value = settings_read("brief", "persisted")

        response = self.client.put("/sophie/settings", json={"answer_density": "brief"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["settings"]["answer_density"], "brief")
        self.service.update_partial.assert_called_once()

    def test_put_rejects_secret_field_without_calling_service(self):
        response = self.client.put("/sophie/settings", json={"token": "must-not-store"})

        self.assertEqual(response.status_code, 422)
        self.service.update_partial.assert_not_called()

    def test_put_reports_storage_failure(self):
        self.service.update_partial.side_effect = SettingsStoreError("settings_write_failed")

        response = self.client.put("/sophie/settings", json={"answer_density": "brief"})

        self.assertEqual(response.status_code, 503)
        self.assertIn("保存", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
