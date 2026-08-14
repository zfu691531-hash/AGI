import importlib.util
import os
import socket
import sys
from pathlib import Path
from urllib.parse import urlparse

from AGI.config import agi_settings
from AGI.services.voice_input_service import discover_asr_assets
from Base.Config.setting import settings
from Sophie.runtime.hermes import HermesRuntimeConfig, HermesRuntimeConfigurationError
from Sophie.settings.keychain import MacOSKeychainCredentialStore


def _module_available(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def _streaming_asr_assets_ready() -> bool:
    model_dir = Path(os.path.expanduser(agi_settings.voice_streaming_asr_model_path))
    if not (model_dir / "tokens.txt").is_file():
        return False
    families = (
        ("encoder-epoch-20-avg-1-chunk-16-left-128.int8.onnx", "encoder.int8.onnx", "encoder-epoch-99-avg-1.int8.onnx", "encoder-epoch-99-avg-1.onnx"),
        ("decoder-epoch-20-avg-1-chunk-16-left-128.onnx", "decoder.onnx", "decoder-epoch-99-avg-1.int8.onnx", "decoder-epoch-99-avg-1.onnx"),
        ("joiner-epoch-20-avg-1-chunk-16-left-128.int8.onnx", "joiner.int8.onnx", "joiner-epoch-99-avg-1.int8.onnx", "joiner-epoch-99-avg-1.onnx"),
    )
    return all(any((model_dir / name).is_file() for name in names) for names in families)


def _tcp_ready(host: str, port: int, timeout: float = 0.2) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _host_port(value: str | None, default_host: str, default_port: int) -> tuple[str, int]:
    raw = (value or "").strip()
    if not raw:
        return default_host, default_port
    parsed = urlparse(raw if "://" in raw else f"//{raw}")
    return parsed.hostname or default_host, parsed.port or default_port


def build_runtime_dependencies() -> dict[str, dict[str, object]]:
    minio_host, minio_port = _host_port(settings.minio.endpoint, "127.0.0.1", 9000)
    milvus_host, milvus_port = _host_port(
        settings.milvus.uri,
        settings.milvus.host or "127.0.0.1",
        settings.milvus.port or 19530,
    )
    neo4j_host, neo4j_port = _host_port(settings.neo4j.uri, "127.0.0.1", 7687)
    ollama_host, ollama_port = _host_port(
        agi_settings.memory_embedding_ollama_url,
        "127.0.0.1",
        11434,
    )
    targets = {
        "mysql": (settings.mysql.host or "127.0.0.1", settings.mysql.port or 3306),
        "redis": (settings.redis.host or "127.0.0.1", settings.redis.port or 6379),
        "minio": (minio_host, minio_port),
        "milvus": (milvus_host, milvus_port),
        "neo4j": (neo4j_host, neo4j_port),
        "ollama": (ollama_host, ollama_port),
        "livekit": _host_port(agi_settings.livekit_url, "127.0.0.1", 7880),
    }
    return {
        name: {"ready": _tcp_ready(host, port), "required": name != "livekit"}
        for name, (host, port) in targets.items()
    }


def _feature(enabled: bool, *, provider: str, reason: str = "", status: str | None = None, **extra) -> dict:
    return {
        "enabled": enabled,
        "status": status or ("available" if enabled else "unavailable"),
        "provider": provider,
        "reason": reason,
        **extra,
    }


def _missing(dependencies: dict[str, dict[str, object]], names: tuple[str, ...]) -> list[str]:
    return [name for name in names if not dependencies[name]["ready"]]


def build_capabilities() -> dict:
    dependencies = build_runtime_dependencies()
    asr_binary, asr_model = discover_asr_assets()
    voice_asr_configured = bool(asr_binary and asr_model)
    piper_configured = all(
        [agi_settings.voice_tts_binary_path, agi_settings.voice_tts_model_path]
    )
    voice_configured = voice_asr_configured and (sys.platform == "darwin" or piper_configured)
    voice_provider = "whisper.cpp/macos-say" if sys.platform == "darwin" else "whisper.cpp/piper"
    livekit_installed = _module_available("livekit")
    streaming_asr_ready = _module_available("sherpa_onnx") and _streaming_asr_assets_ready()
    fast_tts_ready = (
        Path(os.path.expanduser(agi_settings.fast_tts_python_path)).is_file()
        and (Path(os.path.expanduser(agi_settings.fast_tts_model)) / "kokoro-v1_0.safetensors").is_file()
    )
    realtime_voice_ready = livekit_installed and streaming_asr_ready and fast_tts_ready and bool(dependencies["livekit"]["ready"])
    drawing_enabled = bool(agi_settings.enable_drawing)
    cloud_chat_ready = bool(settings.dashscope.api_key or settings.deepseek.api_key)
    local_chat_ready = bool(dependencies["ollama"]["ready"])
    chat_ready = cloud_chat_ready or local_chat_ready
    knowledge_missing = _missing(dependencies, ("mysql", "minio", "milvus", "ollama"))
    memory_missing = _missing(dependencies, ("mysql", "redis", "milvus", "neo4j", "ollama"))
    try:
        hermes_config = HermesRuntimeConfig.from_environment()
        hermes_host, hermes_port = _host_port(hermes_config.base_url, "127.0.0.1", 8642)
        hermes_endpoint_ready = _tcp_ready(hermes_host, hermes_port)
        hermes_enabled = hermes_config.enabled and hermes_endpoint_ready
        hermes_reason = (
            ""
            if hermes_enabled
            else "Hermes 已关闭。" if not hermes_config.enabled else "Hermes API 尚未响应。"
        )
        hermes_mode = hermes_config.mode
    except HermesRuntimeConfigurationError:
        hermes_enabled = False
        hermes_reason = "Hermes 配置无效，请检查本机 Runtime 模式、地址和密钥。"
        hermes_mode = "invalid"
    return {
        "dependencies": dependencies,
        "chat": {
            "enabled": chat_ready,
            "status": "available" if cloud_chat_ready and local_chat_ready else "degraded" if chat_ready else "unavailable",
            "provider": "deepseek/qwen",
            "model": "cloud-auto",
            "reason": "" if chat_ready else "云端模型未配置，且本地 Ollama 未响应。",
            "cloud_ready": cloud_chat_ready,
            "local_fallback_ready": local_chat_ready,
            "local_fallback_provider": "ollama",
        },
        "desktop": {
            "enabled": sys.platform == "darwin",
            "provider": "macos",
            "reason": "" if sys.platform == "darwin" else "桌面执行器当前只支持 macOS。",
        },
        "weather": {
            "enabled": True,
            "provider": "open-meteo",
            "reason": "实时天气需要本机网络连接。",
        },
        "news": {
            "enabled": True,
            "reason": "RSS/网页检索会按来源可用性降级。",
        },
        "drawing": {
            "enabled": drawing_enabled,
            "provider": "dashscope",
            "model": agi_settings.image_model,
            "reason": ""
            if drawing_enabled
            else "绘画功能未启用。当前 Qwen Image 调用尚未通过本地验证，需设置 AGI_ENABLE_DRAWING=true 后再开放。",
        },
        "voice": {
            "enabled": voice_configured,
            "provider": voice_provider,
            "input_enabled": voice_asr_configured,
            "reply_enabled": sys.platform == "darwin" or piper_configured,
            "max_recording_seconds": agi_settings.voice_input_max_seconds,
            "reason": ""
            if voice_configured
            else "语音运行时未配置，需要 whisper.cpp 二进制和模型路径。",
        },
        "realtime_voice": {
            "enabled": realtime_voice_ready,
            "status": "available" if realtime_voice_ready else "unavailable",
            "provider": "livekit/sherpa-onnx/kokoro",
            "model": "cloud-auto",
            "reason": "" if realtime_voice_ready else "需要 LiveKit、Sherpa-ONNX 流式模型和 Kokoro 本地音色运行时。",
        },
        "documents": {
            "enabled": True,
            "parsers": {
                "txt": True,
                "md": True,
                "pdf": _module_available("PyPDF2"),
                "docx": _module_available("docx"),
            },
            "reason": "txt/md 可直接解析；pdf/docx 依赖运行环境中的 PyPDF2/python-docx。",
        },
        "knowledge": _feature(
            not knowledge_missing,
            provider="mysql/minio/milvus/ollama-bge-m3",
            reason="" if not knowledge_missing else f"缺少运行依赖：{', '.join(knowledge_missing)}。",
            missing_dependencies=knowledge_missing,
        ),
        "memory": _feature(
            not memory_missing,
            provider="mysql/redis/milvus/neo4j/ollama",
            reason="" if not memory_missing else f"缺少运行依赖：{', '.join(memory_missing)}。",
            missing_dependencies=memory_missing,
        ),
        "agents": _feature(
            bool(dependencies["mysql"]["ready"]),
            provider="registry/mysql",
            reason="" if dependencies["mysql"]["ready"] else "MySQL 尚未响应。",
        ),
        "datasets": _feature(
            bool(dependencies["mysql"]["ready"] and dependencies["minio"]["ready"]),
            provider="mysql/minio",
            reason="当前支持导入、校验和任务配置；训练与评测执行器尚未接入。",
            status="partial",
            execution_ready=False,
        ),
        "hermes_desktop": _feature(
            hermes_enabled,
            provider="hermes-agent/cua",
            reason=hermes_reason,
            status="available" if hermes_enabled else "disabled" if hermes_mode == "disabled" else "unavailable",
            mode=hermes_mode,
        ),
        "automation": _feature(
            bool(dependencies["mysql"]["ready"]),
            provider="mysql/task-scheduler",
            reason="已支持持久化定时任务；事件触发、多步骤工作流和断点恢复仍待接入。",
            status="partial" if dependencies["mysql"]["ready"] else "unavailable",
            time_trigger_ready=bool(dependencies["mysql"]["ready"]),
            event_trigger_ready=False,
            workflow_recovery_ready=False,
        ),
        "credentials": _feature(
            MacOSKeychainCredentialStore().available,
            provider="macos-keychain",
            reason="模型 API 密钥可写入系统钥匙串；网站账号绑定和自动填充仍未接入。",
            status="partial" if MacOSKeychainCredentialStore().available else "unavailable",
            model_provider_secrets_ready=MacOSKeychainCredentialStore().available,
            account_binding_ready=False,
        ),
        "office_connectors": _feature(False, provider="none", reason="邮件、日历、消息和 Office 连接器尚未接入。", status="planned"),
    }
