import unittest
from unittest.mock import Mock

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from AGI.api.dependencies import get_sophie_local_admin_user_id, get_sophie_local_user_id
from Sophie.api.router import (
    get_model_provider_settings_service,
    get_sophie_settings_service,
    router,
)
from Sophie.settings.model_providers import ModelProviderConfigurationError
from Sophie.settings.schemas import (
    ModelProviderSettings,
    ModelProviderTestResult,
    SophieSettings,
    SophieSettingsRead,
)
from Sophie.settings.service import SettingsStoreError


def settings_read(answer_density="balanced", source="fallback"):
    return SophieSettingsRead(settings=SophieSettings(answer_density=answer_density), source=source, capabilities={})


class SophieSettingsApiTest(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router)
        self.service = Mock()
        app.dependency_overrides[get_sophie_local_user_id] = lambda: "sophie-local-user"
        app.dependency_overrides[get_sophie_local_admin_user_id] = lambda: "sophie-local-user"
        app.dependency_overrides[get_sophie_settings_service] = lambda: self.service
        self.model_provider_service = Mock()
        app.dependency_overrides[get_model_provider_settings_service] = lambda: self.model_provider_service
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

    def test_model_provider_response_never_contains_key(self):
        self.model_provider_service.list.return_value = [
            ModelProviderSettings(
                id="qwen",
                label="Qwen",
                description="Cloud",
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                model="qwen3-max",
                editable=True,
                api_key_supported=True,
                api_key_configured=True,
                api_key_hint="••••••••",
                credential_source="project_env",
                storage_location="project .env",
                effective_scope="restart",
            ),
        ]

        response = self.client.get("/sophie/settings/model-providers")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("sk-", response.text)
        self.assertIn("••••••••", response.text)

    def test_model_provider_update_passes_secret_without_echoing_it(self):
        self.model_provider_service.update.return_value = ModelProviderSettings(
            id="deepseek",
            label="DeepSeek",
            description="Cloud",
            base_url="https://api.deepseek.com",
            model="deepseek-chat",
            editable=True,
            api_key_supported=True,
            api_key_configured=True,
            api_key_hint="••••••••",
            credential_source="project_env",
            storage_location="project .env",
            effective_scope="restart",
            restart_required=True,
        )

        response = self.client.put(
            "/sophie/settings/model-providers/deepseek",
            json={
                "base_url": "https://api.deepseek.com",
                "model": "deepseek-chat",
                "api_key_action": "replace",
                "api_key": "sk-never-return",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("sk-never-return", response.text)
        request = self.model_provider_service.update.call_args.args[1]
        self.assertEqual(request.api_key.get_secret_value(), "sk-never-return")

    def test_process_managed_provider_returns_actionable_conflict(self):
        self.model_provider_service.update.side_effect = ModelProviderConfigurationError(
            "provider_managed_by_process_environment",
        )

        response = self.client.put(
            "/sophie/settings/model-providers/qwen",
            json={
                "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "model": "qwen3-max",
            },
        )

        self.assertEqual(response.status_code, 409)
        self.assertIn("进程环境", response.json()["detail"])

    def test_connection_test_returns_sanitized_status(self):
        self.model_provider_service.test.return_value = ModelProviderTestResult(
            provider_id="qwen",
            ok=True,
            code="connected",
            message="连接成功，服务已接受当前配置。",
            duration_ms=21,
        )

        response = self.client.post(
            "/sophie/settings/model-providers/qwen/test",
            json={"api_key": "sk-test-only"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("sk-test-only", response.text)
        self.assertTrue(response.json()["data"]["ok"])

    def test_invalid_secret_is_rejected_without_echoing_request_body(self):
        self.model_provider_service.update.side_effect = ModelProviderConfigurationError("invalid_api_key")

        response = self.client.put(
            "/sophie/settings/model-providers/deepseek",
            json={
                "base_url": "https://api.deepseek.com",
                "model": "deepseek-chat",
                "api_key_action": "replace",
                "api_key": "sk-secret-that-must-not-echo\n",
            },
        )

        self.assertEqual(response.status_code, 422)
        self.assertNotIn("sk-secret-that-must-not-echo", response.text)

    def test_malformed_secret_shape_is_sanitized_before_validation_response(self):
        self.model_provider_service.update.side_effect = ModelProviderConfigurationError("api_key_required")

        response = self.client.put(
            "/sophie/settings/model-providers/deepseek",
            json={
                "base_url": "https://api.deepseek.com",
                "model": "deepseek-chat",
                "api_key_action": "replace",
                "api_key": {"value": "sk-nested-secret-that-must-not-echo"},
            },
        )

        self.assertEqual(response.status_code, 422)
        self.assertNotIn("sk-nested-secret-that-must-not-echo", response.text)

    def test_credential_admin_dependency_rejects_non_loopback_client(self):
        request = Mock(client=Mock(host="192.168.1.20"))

        with self.assertRaises(HTTPException) as raised:
            get_sophie_local_admin_user_id(request)

        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
