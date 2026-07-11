import importlib.util
import sys

from AGI.config import agi_settings


def _module_available(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def build_capabilities() -> dict:
    voice_asr_configured = all(
        [agi_settings.voice_asr_binary_path, agi_settings.voice_asr_model_path]
    )
    piper_configured = all(
        [agi_settings.voice_tts_binary_path, agi_settings.voice_tts_model_path]
    )
    voice_configured = voice_asr_configured and (sys.platform == "darwin" or piper_configured)
    voice_provider = "whisper.cpp/macos-say" if sys.platform == "darwin" else "whisper.cpp/piper"
    drawing_enabled = bool(agi_settings.enable_drawing)
    return {
        "chat": {
            "enabled": True,
            "provider": "ollama",
            "model": "qwen3:8b",
            "reason": "",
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
            "reason": ""
            if voice_configured
            else "语音运行时未配置，需要 whisper.cpp 二进制和模型路径。",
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
