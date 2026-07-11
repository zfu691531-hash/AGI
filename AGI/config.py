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
    allowed_origins: str = "http://localhost:3020,http://127.0.0.1:3020"
    dependency_check_timeout_seconds: float = 3.0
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
    voice_ffmpeg_path: str = "ffmpeg"
    voice_audio_device: str = "0"
    voice_chunk_seconds: int = 3
    voice_tts_binary_path: str = ""
    voice_tts_model_path: str = ""
    sophie_ui_url: str = "http://127.0.0.1:3020"
    skill_route_threshold: float = 0.55
    memory_extraction_min_importance: float = 0.6

    model_config = SettingsConfigDict(
        env_prefix="AGI_",
        extra="ignore",
    )


agi_settings = AGISettings()


def get_agi_settings() -> AGISettings:
    return agi_settings


def get_agi_allowed_origins() -> list[str]:
    return [item.strip() for item in agi_settings.allowed_origins.split(",") if item.strip()]
