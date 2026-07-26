import importlib.util
import os
import sys
from pathlib import Path

from AGI.config import agi_settings
from AGI.services.voice_input_service import discover_asr_assets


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


def build_capabilities() -> dict:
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
    realtime_voice_ready = livekit_installed and streaming_asr_ready and fast_tts_ready
    drawing_enabled = bool(agi_settings.enable_drawing)
    return {
        "chat": {
            "enabled": True,
            "provider": "deepseek/qwen",
            "model": "cloud-auto",
            "reason": "默认使用云端；鉴权值由本地安全门脱敏，不进入模型请求。",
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
    }
