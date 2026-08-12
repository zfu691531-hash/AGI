from pydantic_settings import SettingsConfigDict

from Base.Config.setting import BaseEnvSettings


class AGISettings(BaseEnvSettings):
    db_name: str = "agi_memory"
    enable_drawing: bool = False
    image_model: str = "qwen-image-2.0-pro"
    minio_bucket: str = "agi-generated-images"
    recent_message_limit: int = 12
    recall_top_k: int = 8
    short_memory_ttl_seconds: int = 7200
    stream_draft_ttl_seconds: int = 1800
    drawing_preference_ttl_seconds: int = 86400
    memory_recall_cache_ttl_seconds: int = 1800
    embedding_dim: int = 1024
    memory_embedding_provider: str = "qwen"
    memory_embedding_model: str = ""
    memory_embedding_ollama_url: str = "http://127.0.0.1:11434"
    memory_embedding_timeout_seconds: float = 120.0
    allowed_origins: str = "http://localhost:3020,http://127.0.0.1:3020"
    dependency_check_timeout_seconds: float = 3.0
    privacy_model_provider: str = "ollama"
    privacy_model: str = "qwen3:8b"
    intent_model_provider: str = "qwen"
    intent_model: str = "qwen3-max"
    timezone: str = "Asia/Shanghai"
    news_rss_feeds: str = "https://news.google.com/rss?hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
    news_search_rss_url_template: str = "https://news.google.com/rss/search?q={query}&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
    news_fetch_timeout_seconds: float = 8.0
    news_max_items: int = 6
    weather_timeout_seconds: float = 8.0
    sophie_default_city: str = ""
    webpage_fetch_timeout_seconds: float = 10.0
    voice_asr_binary_path: str = ""
    voice_asr_model_path: str = ""
    voice_streaming_asr_model_path: str = "~/.cache/sophie/models/sherpa-onnx-streaming-zipformer-multi-zh-hans-2023-12-12"
    voice_streaming_endpoint_silence_seconds: float = 0.4
    voice_streaming_decoding_method: str = "modified_beam_search"
    voice_streaming_hotwords_path: str = ""
    voice_ffmpeg_path: str = "ffmpeg"
    voice_audio_device: str = "0"
    voice_chunk_seconds: int = 3
    voice_input_ttl_seconds: int = 600
    voice_input_max_bytes: int = 25 * 1024 * 1024
    voice_input_max_seconds: int = 120
    voice_refinement_enabled: bool = True
    voice_refinement_model: str = "cloud-auto"
    voice_refinement_timeout_seconds: float = 20.0
    voice_tts_binary_path: str = ""
    voice_tts_model_path: str = ""
    neural_tts_python_path: str = "~/.cache/sophie/cosyvoice-venv/bin/python"
    neural_tts_runtime_path: str = "~/.cache/sophie/runtimes/CosyVoice"
    neural_tts_model: str = "~/.cache/sophie/models/Fun-CosyVoice3-0.5B-2512"
    neural_tts_log_path: str = "~/.cache/sophie/logs/cosyvoice-worker.log"
    neural_tts_startup_timeout_seconds: float = 180.0
    neural_tts_request_timeout_seconds: float = 90.0
    fast_tts_python_path: str = "~/.cache/sophie/tts-venv/bin/python"
    fast_tts_model: str = "~/.cache/sophie/models/Kokoro-82M-bf16"
    livekit_url: str = "ws://127.0.0.1:7880"
    livekit_api_key: str = "devkey"
    livekit_api_secret: str = "secret"
    livekit_agent_name: str = "sophie-realtime-voice"
    realtime_voice_llm_model: str = "cloud-auto"
    livekit_session_ttl_seconds: int = 3600
    voice_runtime_api_url: str = "http://127.0.0.1:8020"
    sophie_ui_url: str = "http://127.0.0.1:3020"
    skill_route_threshold: float = 0.55
    memory_extraction_min_importance: float = 0.6
    memory_extraction_min_confidence: float = 0.65
    memory_jury_extractor_provider: str = "qwen"
    memory_jury_extractor_model: str = ""
    memory_jury_verifier_provider: str = "deepseek"
    memory_jury_verifier_model: str = ""
    memory_jury_critic_provider: str = "qwen"
    # Keep the three jury identities independent without starting Ollama:
    # extractor=qwen3-max, verifier=deepseek, critic=qwen-plus.
    memory_jury_critic_model: str = "qwen-plus"

    model_config = SettingsConfigDict(
        env_prefix="AGI_",
        extra="ignore",
    )


agi_settings = AGISettings()


def get_agi_settings() -> AGISettings:
    return agi_settings


def get_agi_allowed_origins() -> list[str]:
    return [item.strip() for item in agi_settings.allowed_origins.split(",") if item.strip()]
