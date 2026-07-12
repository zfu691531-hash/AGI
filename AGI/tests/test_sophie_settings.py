import unittest
from unittest.mock import patch

from AGI.db.connection import init_agi_tables
from Sophie.settings.schemas import SophieSettings
from Sophie.settings.service import SettingsStoreError, SophieSettingsService


class FakeSettingsStore:
    def __init__(self):
        self.records = {}
        self.write_count = 0

    def get(self, user_id):
        return self.records.get(user_id)

    def upsert(self, user_id, settings_json):
        self.write_count += 1
        self.records[user_id] = settings_json


class FailingSettingsStore:
    def get(self, _user_id):
        raise SettingsStoreError("database unavailable")

    def upsert(self, _user_id, _settings_json):
        raise SettingsStoreError("database unavailable")


class SophieSettingsServiceTest(unittest.TestCase):
    def test_missing_settings_return_safe_fallback_without_persisting(self):
        store = FakeSettingsStore()

        result = SophieSettingsService(store=store).get("sophie-local-user")

        self.assertEqual(result.source, "fallback")
        self.assertEqual(result.settings.answer_density, "balanced")
        self.assertEqual(result.settings.desktop_permission_mode, "unset")
        self.assertEqual(result.settings.location_access, "ask")
        self.assertEqual(result.capabilities["notifications"].status, "planned")
        self.assertEqual(store.write_count, 0)

    def test_explicit_update_persists_for_fresh_service_instance(self):
        store = FakeSettingsStore()
        SophieSettingsService(store=store).update(
            "sophie-local-user",
            SophieSettings(answer_density="brief", desktop_permission_mode="confirm_writes"),
        )

        result = SophieSettingsService(store=store).get("sophie-local-user")

        self.assertEqual(result.source, "persisted")
        self.assertEqual(result.settings.answer_density, "brief")
        self.assertEqual(result.settings.desktop_permission_mode, "confirm_writes")
        self.assertEqual(store.write_count, 1)

    def test_failed_read_uses_safe_fallback_without_write(self):
        result = SophieSettingsService(store=FailingSettingsStore()).get("sophie-local-user")

        self.assertEqual(result.source, "fallback")
        self.assertEqual(result.settings.desktop_permission_mode, "unset")

    def test_extra_secret_field_is_rejected_before_store_write(self):
        store = FakeSettingsStore()

        with self.assertRaises(ValueError):
            SophieSettings.model_validate({"answer_density": "brief", "token": "must-not-store"})

        self.assertEqual(store.write_count, 0)

    def test_table_initialization_includes_sophie_settings_table(self):
        with patch("AGI.models.db.sophie_settings.AGISophieSettings.create_table", return_value=True) as create:
            init_agi_tables()

        create.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
