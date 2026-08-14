import json
import os
import re
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping
from urllib.parse import urlparse

import httpx
from dotenv import dotenv_values

from Base.RicUtils.pathUtils import find_project_root
from Sophie.settings.keychain import (
    CredentialStore,
    CredentialStoreError,
    MacOSKeychainCredentialStore,
    UnavailableCredentialStore,
    clear_hydrated_key,
    mark_hydrated_from_keychain,
    was_hydrated_from_keychain,
)
from Sophie.settings.schemas import (
    ModelProviderId,
    ModelProviderSettings,
    ModelProviderTestRequest,
    ModelProviderTestResult,
    ModelProviderUpdate,
)


class ModelProviderConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProviderDefinition:
    id: ModelProviderId
    label: str
    description: str
    base_url_env: str | None
    model_env: str | None
    api_key_env: str | None
    default_base_url: str
    default_model: str
    allowed_hosts: frozenset[str]
    editable: bool = True


PROVIDERS: dict[ModelProviderId, ProviderDefinition] = {
    "qwen": ProviderDefinition(
        id="qwen",
        label="Qwen / DashScope",
        description="用于云端对话、嵌入与绘图能力。",
        base_url_env="QWEN_BASE_URL",
        model_env="QWEN_DEFAULT_MODEL",
        api_key_env="MY_DASHSCOPE_API_KEY",
        default_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        default_model="qwen3-max",
        allowed_hosts=frozenset({
            "dashscope.aliyuncs.com",
            "dashscope-intl.aliyuncs.com",
            "dashscope-us.aliyuncs.com",
        }),
    ),
    "deepseek": ProviderDefinition(
        id="deepseek",
        label="DeepSeek",
        description="用于已选择 DeepSeek 的 Agent 与记忆评审流程。",
        base_url_env="DEEPSEEK_BASE_URL",
        model_env="DEEPSEEK_DEFAULT_MODEL",
        api_key_env="DEEPSEEK_API_KEY",
        default_base_url="https://api.deepseek.com",
        default_model="deepseek-v4-flash",
        allowed_hosts=frozenset({"api.deepseek.com"}),
    ),
    "ollama": ProviderDefinition(
        id="ollama",
        label="本地 Ollama",
        description="Sophie 默认聊天运行时；模型与地址当前由运行时代码固定。",
        base_url_env=None,
        model_env=None,
        api_key_env=None,
        default_base_url="http://127.0.0.1:11434",
        default_model="qwen3:8b",
        allowed_hosts=frozenset({"127.0.0.1", "localhost"}),
        editable=False,
    ),
}

_MODEL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")


class ProjectEnvFile:
    """Whitelist-only, atomic editor for Sophie-managed provider values."""

    _lock = threading.RLock()

    def __init__(self, path: Path | None = None, process_environment: Mapping[str, str] | None = None):
        self.path = path or (find_project_root() / ".env")
        self.process_environment = process_environment if process_environment is not None else os.environ

    def values(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        return {key: value for key, value in dotenv_values(self.path).items() if isinstance(value, str)}

    def effective(self, key: str, default: str = "") -> tuple[str, str]:
        file_value = self.values().get(key)
        if key in self.process_environment and self.is_process_managed(key):
            return str(self.process_environment[key]), "process_environment"
        if file_value:
            return file_value, "project_env"
        return default, "not_configured"

    def is_process_managed(self, key: str) -> bool:
        if key not in self.process_environment or was_hydrated_from_keychain(key):
            return False
        file_value = self.values().get(key)
        return file_value is None or str(self.process_environment[key]) != file_value

    def update(self, replacements: Mapping[str, str | None]) -> None:
        allowed = {
            value
            for provider in PROVIDERS.values()
            for value in (provider.base_url_env, provider.model_env, provider.api_key_env)
            if value
        }
        if not set(replacements).issubset(allowed):
            raise ModelProviderConfigurationError("unsupported_environment_key")
        for value in replacements.values():
            if value is not None and ("\n" in value or "\r" in value or "\x00" in value):
                raise ModelProviderConfigurationError("invalid_environment_value")

        with self._lock:
            original = self.path.read_text(encoding="utf-8") if self.path.exists() else ""
            remaining = dict(replacements)
            target_keys = set(replacements)
            lines: list[str] = []
            for line in original.splitlines():
                match = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
                key = match.group(1) if match else None
                if key not in target_keys:
                    lines.append(line)
                    continue
                if key not in remaining:
                    continue
                value = remaining.pop(key)
                if value is not None:
                    lines.append(f"{key}={json.dumps(value, ensure_ascii=False)}")
            for key, value in remaining.items():
                if value is not None:
                    lines.append(f"{key}={json.dumps(value, ensure_ascii=False)}")
            content = "\n".join(lines)
            if content:
                content += "\n"
            self.path.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temporary_path = tempfile.mkstemp(prefix=".sophie-env-", dir=self.path.parent)
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temporary_path, 0o600)
                os.replace(temporary_path, self.path)
                os.chmod(self.path, 0o600)
            finally:
                if os.path.exists(temporary_path):
                    os.unlink(temporary_path)


class ModelProviderSettingsService:
    def __init__(
        self,
        env_file: ProjectEnvFile | None = None,
        timeout_seconds: float = 8.0,
        credential_store: CredentialStore | None = None,
    ):
        self.env_file = env_file or ProjectEnvFile()
        self.timeout_seconds = timeout_seconds
        self.credential_store = credential_store or (
            MacOSKeychainCredentialStore() if env_file is None else UnavailableCredentialStore()
        )

    def list(self) -> list[ModelProviderSettings]:
        return [self.get(provider_id) for provider_id in PROVIDERS]

    def get(self, provider_id: ModelProviderId, *, restart_required: bool = False) -> ModelProviderSettings:
        provider = self._provider(provider_id)
        if not provider.editable:
            return ModelProviderSettings(
                id=provider.id,
                label=provider.label,
                description=provider.description,
                base_url=provider.default_base_url,
                model=provider.default_model,
                editable=False,
                api_key_supported=False,
                api_key_configured=False,
                credential_source="not_required",
                storage_location="运行时代码（只读）",
                effective_scope="当前 Sophie 本地聊天运行时",
                restart_required=False,
            )
        base_url, _ = self.env_file.effective(provider.base_url_env or "", provider.default_base_url)
        model, _ = self.env_file.effective(provider.model_env or "", provider.default_model)
        api_key, source = self._effective_api_key(provider)
        process_managed_fields = [
            field
            for field, environment_key in (
                ("base_url", provider.base_url_env),
                ("model", provider.model_env),
                ("api_key", provider.api_key_env),
            )
            if environment_key and self.env_file.is_process_managed(environment_key)
        ]
        return ModelProviderSettings(
            id=provider.id,
            label=provider.label,
            description=provider.description,
            base_url=base_url,
            model=model,
            editable=True,
            api_key_supported=True,
            api_key_configured=bool(api_key),
            api_key_hint=self._masked_hint(api_key) if api_key else None,
            credential_source=source,
            process_managed_fields=process_managed_fields,
            storage_location=(
                "macOS 钥匙串（Sophie 仅在本机运行时读取）"
                if source == "macos_keychain"
                else "启动 Sophie 的进程环境（页面只读）"
                if source == "process_environment"
                else "项目根目录 .env（兼容旧配置，替换密钥后迁移至钥匙串）"
            ),
            effective_scope=f"{provider.label} 的新建客户端；后端重启后生效",
            restart_required=restart_required,
        )

    def update(self, provider_id: ModelProviderId, update: ModelProviderUpdate) -> ModelProviderSettings:
        provider = self._provider(provider_id)
        if not provider.editable:
            raise ModelProviderConfigurationError("provider_is_read_only")
        self._validate_base_url(provider, update.base_url)
        self._validate_model(update.model)
        secret = update.api_key.get_secret_value().strip() if update.api_key else ""
        self._validate_secret_action(update.api_key_action, secret, update.api_key is not None)
        managed_keys = (provider.base_url_env, provider.model_env, provider.api_key_env)
        external = {
            key
            for key in managed_keys
            if key and self.env_file.is_process_managed(key)
        }
        requested = {provider.base_url_env, provider.model_env}
        if update.api_key_action != "keep":
            requested.add(provider.api_key_env)
        if external.intersection(requested):
            raise ModelProviderConfigurationError("provider_managed_by_process_environment")
        replacements: dict[str, str | None] = {
            provider.base_url_env or "": update.base_url.strip(),
            provider.model_env or "": update.model.strip(),
        }
        credential_key = provider.api_key_env or ""
        if update.api_key_action == "replace":
            if self.credential_store.available:
                try:
                    self.credential_store.set(provider.id, secret)
                except CredentialStoreError as exc:
                    raise ModelProviderConfigurationError("keychain_write_failed") from exc
                replacements[credential_key] = None
                self.env_file.process_environment[credential_key] = secret
                mark_hydrated_from_keychain(credential_key)
            else:
                replacements[credential_key] = secret
        elif update.api_key_action == "clear":
            if self.credential_store.available:
                try:
                    self.credential_store.delete(provider.id)
                except CredentialStoreError as exc:
                    raise ModelProviderConfigurationError("keychain_delete_failed") from exc
            replacements[credential_key] = None
            if was_hydrated_from_keychain(credential_key):
                self.env_file.process_environment.pop(credential_key, None)
                clear_hydrated_key(credential_key)
        self.env_file.update(replacements)
        return self.get(provider_id, restart_required=True)

    def test(self, provider_id: ModelProviderId, request: ModelProviderTestRequest) -> ModelProviderTestResult:
        provider = self._provider(provider_id)
        started = time.monotonic()
        base_url = (request.base_url or self.get(provider_id).base_url).strip()
        model = (request.model or self.get(provider_id).model).strip()
        try:
            self._validate_base_url(provider, base_url)
            self._validate_model(model)
        except ModelProviderConfigurationError:
            return self._result(provider_id, started, False, "invalid_configuration", "服务地址或模型名称无效。")

        if provider.api_key_env:
            api_key = request.api_key.get_secret_value().strip() if request.api_key else self._effective_api_key(provider)[0]
            if not self._valid_secret(api_key):
                return self._result(provider_id, started, False, "invalid_configuration", "API 密钥格式无效。")
            if not api_key:
                return self._result(provider_id, started, False, "not_configured", "请先输入或保存 API 密钥。")
            endpoint = f"{base_url.rstrip('/')}/models"
            headers = {"Authorization": f"Bearer {api_key}"}
        else:
            endpoint = f"{base_url.rstrip('/')}/api/tags"
            headers = {}

        try:
            with httpx.Client(
                timeout=self.timeout_seconds,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.get(endpoint, headers=headers)
        except (httpx.TimeoutException, httpx.NetworkError):
            return self._result(provider_id, started, False, "unreachable", "无法连接服务，请检查服务是否运行及网络设置。")
        except httpx.HTTPError:
            return self._result(provider_id, started, False, "service_error", "连接测试失败，上游详情已安全隐藏。")

        if 200 <= response.status_code < 300:
            if not self._response_includes_model(response, model, provider.id):
                return self._result(provider_id, started, False, "invalid_configuration", "服务已连接，但没有发现当前模型。")
            return self._result(provider_id, started, True, "connected", "连接成功，服务已接受当前配置。")
        if response.status_code == 429:
            return self._result(provider_id, started, True, "rate_limited", "服务可达且凭据已识别，但当前触发了限流。")
        if response.status_code in (401, 403):
            return self._result(provider_id, started, False, "unauthorized", "服务拒绝了当前凭据，请替换密钥后重试。")
        return self._result(provider_id, started, False, "service_error", "服务已响应，但当前配置不可用。")

    @staticmethod
    def _masked_hint(secret: str) -> str:
        return "••••••••"

    def _effective_api_key(self, provider: ProviderDefinition) -> tuple[str, str]:
        environment_key = provider.api_key_env or ""
        if environment_key in self.env_file.process_environment:
            if was_hydrated_from_keychain(environment_key):
                return str(self.env_file.process_environment[environment_key]), "macos_keychain"
            if self.env_file.is_process_managed(environment_key):
                return str(self.env_file.process_environment[environment_key]), "process_environment"
            file_value = self.env_file.values().get(environment_key)
            if file_value:
                return file_value, "project_env"
        if self.credential_store.available:
            try:
                secret = self.credential_store.get(provider.id)
            except CredentialStoreError:
                secret = None
            if secret:
                return secret, "macos_keychain"
        return self.env_file.effective(environment_key)

    @staticmethod
    def _response_includes_model(response: httpx.Response, model: str, provider_id: ModelProviderId) -> bool:
        try:
            payload = response.json()
        except (ValueError, TypeError):
            return True
        items = payload.get("models") if provider_id == "ollama" else payload.get("data")
        if not isinstance(items, list) or not items:
            return True
        names = {
            str(item.get("name") or item.get("model") or item.get("id"))
            for item in items
            if isinstance(item, dict) and (item.get("name") or item.get("model") or item.get("id"))
        }
        return not names or model in names

    @staticmethod
    def _validate_model(model: str) -> None:
        if not _MODEL_PATTERN.fullmatch(model.strip()):
            raise ModelProviderConfigurationError("invalid_model")

    @classmethod
    def _validate_secret_action(cls, action: str, secret: str, provided: bool) -> None:
        if action == "replace" and not secret:
            raise ModelProviderConfigurationError("api_key_required")
        if action != "replace" and provided:
            raise ModelProviderConfigurationError("unexpected_api_key")
        if action == "replace" and not cls._valid_secret(secret):
            raise ModelProviderConfigurationError("invalid_api_key")

    @staticmethod
    def _valid_secret(secret: str) -> bool:
        return len(secret) <= 8192 and not any(value in secret for value in ("\n", "\r", "\x00"))

    @staticmethod
    def _validate_base_url(provider: ProviderDefinition, base_url: str) -> None:
        parsed = urlparse(base_url.strip())
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ModelProviderConfigurationError("invalid_base_url")
        if provider.id == "ollama":
            if parsed.scheme != "http" or parsed.hostname not in provider.allowed_hosts or parsed.port != 11434:
                raise ModelProviderConfigurationError("invalid_base_url")
            return
        if parsed.scheme != "https" or parsed.hostname not in provider.allowed_hosts:
            raise ModelProviderConfigurationError("invalid_base_url")

    @staticmethod
    def _provider(provider_id: ModelProviderId) -> ProviderDefinition:
        try:
            return PROVIDERS[provider_id]
        except KeyError as exc:
            raise ModelProviderConfigurationError("unsupported_provider") from exc

    @staticmethod
    def _result(provider_id, started, ok, code, message) -> ModelProviderTestResult:
        return ModelProviderTestResult(
            provider_id=provider_id,
            ok=ok,
            code=code,
            message=message,
            duration_ms=max(0, int((time.monotonic() - started) * 1000)),
        )
