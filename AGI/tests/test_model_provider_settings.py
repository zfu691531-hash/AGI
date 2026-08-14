import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from Sophie.settings.model_providers import (
    ModelProviderConfigurationError,
    ModelProviderSettingsService,
    ProjectEnvFile,
)
from Sophie.settings.keychain import clear_hydrated_key
from Sophie.settings.schemas import ModelProviderTestRequest, ModelProviderUpdate


class ModelProviderSettingsServiceTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.env_path = Path(self.temporary_directory.name) / ".env"
        self.env_file = ProjectEnvFile(self.env_path, process_environment={})
        self.service = ModelProviderSettingsService(self.env_file, timeout_seconds=0.1)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_provider_response_only_contains_masked_key_hint(self):
        secret = "sk-sensitive-value-1234"
        self.env_path.write_text(f'MY_DASHSCOPE_API_KEY="{secret}"\n', encoding="utf-8")

        payload = self.service.get("qwen").model_dump_json()

        self.assertNotIn(secret, payload)
        self.assertNotIn("1234", payload)
        self.assertIn("••••••••", payload)
        self.assertTrue(self.service.get("qwen").api_key_configured)

    def test_update_atomically_persists_whitelisted_values_with_private_permissions(self):
        result = self.service.update(
            "deepseek",
            ModelProviderUpdate(
                base_url="https://api.deepseek.com",
                model="deepseek-reasoner",
                api_key_action="replace",
                api_key="sk-new-secret",
            ),
        )

        values = self.env_file.values()
        self.assertEqual(values["DEEPSEEK_DEFAULT_MODEL"], "deepseek-reasoner")
        self.assertEqual(values["DEEPSEEK_API_KEY"], "sk-new-secret")
        self.assertTrue(result.restart_required)
        self.assertEqual(stat.S_IMODE(self.env_path.stat().st_mode), 0o600)

    def test_available_keychain_replaces_plaintext_project_secret(self):
        class MemoryCredentialStore:
            available = True

            def __init__(self):
                self.values = {}

            def get(self, account):
                return self.values.get(account)

            def set(self, account, secret):
                self.values[account] = secret

            def delete(self, account):
                self.values.pop(account, None)

        store = MemoryCredentialStore()
        environment = {}
        env_file = ProjectEnvFile(self.env_path, process_environment=environment)
        service = ModelProviderSettingsService(env_file, credential_store=store)
        try:
            result = service.update(
                "deepseek",
                ModelProviderUpdate(
                    base_url="https://api.deepseek.com",
                    model="deepseek-chat",
                    api_key_action="replace",
                    api_key="sk-keychain-only",
                ),
            )

            self.assertEqual(store.values, {"deepseek": "sk-keychain-only"})
            self.assertNotIn("DEEPSEEK_API_KEY", env_file.values())
            self.assertEqual(result.credential_source, "macos_keychain")
            self.assertIn("钥匙串", result.storage_location)
            self.assertNotIn("sk-keychain-only", result.model_dump_json())

            cleared = service.update(
                "deepseek",
                ModelProviderUpdate(
                    base_url="https://api.deepseek.com",
                    model="deepseek-chat",
                    api_key_action="clear",
                ),
            )
            self.assertEqual(store.values, {})
            self.assertFalse(cleared.api_key_configured)
        finally:
            clear_hydrated_key("DEEPSEEK_API_KEY")

    def test_update_removes_duplicate_managed_entries(self):
        self.env_path.write_text(
            'DEEPSEEK_DEFAULT_MODEL="old-one"\n'
            'export DEEPSEEK_DEFAULT_MODEL="old-two"\n',
            encoding="utf-8",
        )

        self.service.update(
            "deepseek",
            ModelProviderUpdate(
                base_url="https://api.deepseek.com",
                model="deepseek-chat",
            ),
        )

        lines = [line for line in self.env_path.read_text(encoding="utf-8").splitlines() if "DEEPSEEK_DEFAULT_MODEL" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("deepseek-chat", lines[0])

    def test_clear_removes_key_without_returning_previous_value(self):
        self.env_path.write_text(
            'DEEPSEEK_BASE_URL="https://api.deepseek.com"\n'
            'DEEPSEEK_DEFAULT_MODEL="deepseek-chat"\n'
            'DEEPSEEK_API_KEY="sk-delete-me"\n',
            encoding="utf-8",
        )

        result = self.service.update(
            "deepseek",
            ModelProviderUpdate(
                base_url="https://api.deepseek.com",
                model="deepseek-chat",
                api_key_action="clear",
            ),
        )

        self.assertNotIn("DEEPSEEK_API_KEY", self.env_file.values())
        self.assertFalse(result.api_key_configured)
        self.assertNotIn("sk-delete-me", result.model_dump_json())

    def test_process_environment_credentials_are_read_only(self):
        service = ModelProviderSettingsService(ProjectEnvFile(
            self.env_path,
            process_environment={
                "DEEPSEEK_BASE_URL": "https://api.deepseek.com",
                "DEEPSEEK_DEFAULT_MODEL": "deepseek-chat",
                "DEEPSEEK_API_KEY": "external-secret",
            },
        ))

        state = service.get("deepseek")
        self.assertEqual(state.credential_source, "process_environment")
        self.assertEqual(set(state.process_managed_fields), {"base_url", "model", "api_key"})
        with self.assertRaisesRegex(ModelProviderConfigurationError, "process_environment"):
            service.update(
                "deepseek",
                ModelProviderUpdate(
                    base_url=state.base_url,
                    model=state.model,
                    api_key_action="replace",
                    api_key="replacement",
                ),
            )

    def test_dotenv_injected_value_is_still_treated_as_editable_project_config(self):
        self.env_path.write_text(
            'DEEPSEEK_BASE_URL="https://api.deepseek.com"\n'
            'DEEPSEEK_DEFAULT_MODEL="deepseek-chat"\n'
            'DEEPSEEK_API_KEY="dotenv-secret"\n',
            encoding="utf-8",
        )
        service = ModelProviderSettingsService(ProjectEnvFile(
            self.env_path,
            process_environment={
                "DEEPSEEK_BASE_URL": "https://api.deepseek.com",
                "DEEPSEEK_DEFAULT_MODEL": "deepseek-chat",
                "DEEPSEEK_API_KEY": "dotenv-secret",
            },
        ))

        state = service.get("deepseek")

        self.assertEqual(state.credential_source, "project_env")
        self.assertEqual(state.process_managed_fields, [])

    def test_invalid_secret_is_rejected_at_service_boundary(self):
        with self.assertRaisesRegex(ModelProviderConfigurationError, "invalid_api_key"):
            self.service.update(
                "deepseek",
                ModelProviderUpdate(
                    base_url="https://api.deepseek.com",
                    model="deepseek-chat",
                    api_key_action="replace",
                    api_key="sk-secret\nleak",
                ),
            )

    def test_connection_test_never_returns_upstream_body_or_secret(self):
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.get.return_value = Mock(status_code=401, text="secret echoed by upstream")
        with patch("Sophie.settings.model_providers.httpx.Client", return_value=client):
            result = self.service.test(
                "qwen",
                ModelProviderTestRequest(
                    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                    model="qwen3-max",
                    api_key="sk-test-only",
                ),
            )

        self.assertFalse(result.ok)
        self.assertEqual(result.code, "unauthorized")
        payload = result.model_dump_json()
        self.assertNotIn("sk-test-only", payload)
        self.assertNotIn("secret echoed", payload)

    def test_connection_test_verifies_configured_model_when_catalog_is_available(self):
        response = Mock(status_code=200)
        response.json.return_value = {"data": [{"id": "qwen-plus"}]}
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.get.return_value = response
        with patch("Sophie.settings.model_providers.httpx.Client", return_value=client):
            result = self.service.test(
                "qwen",
                ModelProviderTestRequest(
                    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                    model="qwen3-max",
                    api_key="sk-test-only",
                ),
            )

        self.assertFalse(result.ok)
        self.assertEqual(result.code, "invalid_configuration")
        self.assertIn("模型", result.message)

    def test_connection_test_rejects_secret_exfiltration_host_before_request(self):
        with patch("Sophie.settings.model_providers.httpx.Client") as client:
            result = self.service.test(
                "qwen",
                ModelProviderTestRequest(
                    base_url="https://attacker.example/v1",
                    model="qwen3-max",
                    api_key="sk-must-not-send",
                ),
            )

        self.assertEqual(result.code, "invalid_configuration")
        client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
