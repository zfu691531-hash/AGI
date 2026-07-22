import json
from copy import deepcopy
from typing import Protocol

from Sophie.settings.schemas import (
    SAFE_DEFAULT_SETTINGS,
    SophieSettings,
    SophieSettingsCapability,
    SophieSettingsRead,
    SophieSettingsUpdate,
)

from AGI.models.db.sophie_settings import AGISophieSettings


class SettingsStoreError(RuntimeError):
    pass


class SophieSettingsStore(Protocol):
    def get(self, user_id: str) -> str | None: ...

    def upsert(self, user_id: str, settings_json: str) -> None: ...


class MySQLSophieSettingsStore:
    def get(self, user_id: str) -> str | None:
        try:
            row = AGISophieSettings.find_one_by(user_id=user_id)
        except Exception as exc:
            raise SettingsStoreError("settings_read_failed") from exc
        return row.settings_json if row else None

    def upsert(self, user_id: str, settings_json: str) -> None:
        try:
            row = AGISophieSettings.find_one_by(user_id=user_id)
            if row:
                if not row.update(settings_json=settings_json, version=row.version + 1):
                    raise SettingsStoreError("settings_write_failed")
                return
            if AGISophieSettings(user_id=user_id, settings_json=settings_json).save() < 0:
                raise SettingsStoreError("settings_write_failed")
        except SettingsStoreError:
            raise
        except Exception as exc:
            raise SettingsStoreError("settings_write_failed") from exc


def _capabilities() -> dict[str, SophieSettingsCapability]:
    return {
        "answer_density": SophieSettingsCapability(status="planned", message="偏好已保存，回答组织能力尚未接入。"),
        "location_access": SophieSettingsCapability(status="active", message="天气请求会按此设置决定是否请求浏览器定位。"),
        "network_policy": SophieSettingsCapability(status="planned", message="偏好已保存，联网确认能力尚未接入。"),
        "desktop_permission_mode": SophieSettingsCapability(status="active", message="已接入 Tool/MCP Runtime；更严格的组件策略和安全门始终优先。"),
        "notifications": SophieSettingsCapability(status="planned", message="偏好已保存，通知能力尚未接入。"),
        "data_retention": SophieSettingsCapability(status="planned", message="偏好已保存，数据清理能力尚未接入。"),
    }


class SophieSettingsService:
    def __init__(self, store: SophieSettingsStore):
        self.store = store

    def get(self, user_id: str) -> SophieSettingsRead:
        try:
            settings_json = self.store.get(user_id)
        except SettingsStoreError:
            settings_json = None
        if settings_json is None:
            return SophieSettingsRead(
                settings=deepcopy(SAFE_DEFAULT_SETTINGS),
                source="fallback",
                capabilities=_capabilities(),
            )
        return SophieSettingsRead(
            settings=SophieSettings.model_validate_json(settings_json),
            source="persisted",
            capabilities=_capabilities(),
        )

    def update(self, user_id: str, settings: SophieSettings) -> SophieSettingsRead:
        self.store.upsert(user_id, json.dumps(settings.model_dump(), ensure_ascii=False, sort_keys=True))
        return SophieSettingsRead(settings=settings, source="persisted", capabilities=_capabilities())

    def update_partial(self, user_id: str, update: SophieSettingsUpdate) -> SophieSettingsRead:
        current = self.get(user_id).settings
        settings = current.model_copy(update=update.model_dump(exclude_none=True))
        return self.update(user_id, settings)
