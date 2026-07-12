from typing import Literal

from pydantic import BaseModel, ConfigDict


class SophieSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_density: Literal["brief", "balanced", "detailed"] = "balanced"
    network_policy: Literal["ask_when_realtime", "allow_realtime", "block_realtime"] = "ask_when_realtime"
    location_access: Literal["ask", "deny"] = "ask"
    desktop_permission_mode: Literal["unset", "auto_read_write", "confirm_writes", "confirm_all"] = "unset"
    notifications: Literal["off", "on"] = "off"
    data_retention: Literal["standard", "minimal"] = "standard"


class SophieSettingsCapability(BaseModel):
    status: Literal["active", "planned"]
    message: str


class SophieSettingsRead(BaseModel):
    settings: SophieSettings
    source: Literal["persisted", "fallback"]
    capabilities: dict[str, SophieSettingsCapability]


class SophieSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_density: Literal["brief", "balanced", "detailed"] | None = None
    network_policy: Literal["ask_when_realtime", "allow_realtime", "block_realtime"] | None = None
    location_access: Literal["ask", "deny"] | None = None
    desktop_permission_mode: Literal["unset", "auto_read_write", "confirm_writes", "confirm_all"] | None = None
    notifications: Literal["off", "on"] | None = None
    data_retention: Literal["standard", "minimal"] | None = None


SAFE_DEFAULT_SETTINGS = SophieSettings()
