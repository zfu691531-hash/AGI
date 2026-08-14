from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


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


ModelProviderId = Literal["qwen", "deepseek", "ollama"]
CredentialSource = Literal["macos_keychain", "project_env", "process_environment", "not_configured", "not_required"]


class ModelProviderSettings(BaseModel):
    id: ModelProviderId
    label: str
    description: str
    base_url: str
    model: str
    editable: bool
    testable: bool = True
    api_key_supported: bool
    api_key_configured: bool
    api_key_hint: str | None = None
    credential_source: CredentialSource
    process_managed_fields: list[Literal["base_url", "model", "api_key"]] = Field(default_factory=list)
    storage_location: str
    effective_scope: str
    restart_required: bool = False


class ModelProviderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str = Field(min_length=1, max_length=512)
    model: str = Field(min_length=1, max_length=128)
    api_key_action: Literal["keep", "replace", "clear"] = "keep"
    api_key: SecretStr | None = None

    @field_validator("api_key", mode="before")
    @classmethod
    def protect_malformed_secret_input(cls, value):
        if value is None or isinstance(value, SecretStr):
            return value
        return SecretStr(value) if isinstance(value, str) else SecretStr("")


class ModelProviderTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str | None = Field(default=None, min_length=1, max_length=512)
    model: str | None = Field(default=None, min_length=1, max_length=128)
    api_key: SecretStr | None = None

    @field_validator("api_key", mode="before")
    @classmethod
    def protect_malformed_secret_input(cls, value):
        if value is None or isinstance(value, SecretStr):
            return value
        return SecretStr(value) if isinstance(value, str) else SecretStr("")


class ModelProviderTestResult(BaseModel):
    provider_id: ModelProviderId
    ok: bool
    code: Literal[
        "connected",
        "rate_limited",
        "not_configured",
        "unauthorized",
        "unreachable",
        "invalid_configuration",
        "service_error",
    ]
    message: str
    duration_ms: int


SAFE_DEFAULT_SETTINGS = SophieSettings()
