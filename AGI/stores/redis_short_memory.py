import json
import logging
from typing import Any, Dict, List, Optional

from AGI.config import agi_settings
from Base.Client.redisClient import RedisClient

logger = logging.getLogger(__name__)


class RedisShortMemoryStore:
    """AGI-specific Redis short-term memory store."""

    def __init__(self, client: Optional[RedisClient] = None):
        self.redis = client or RedisClient()
        self.enabled = False
        try:
            self.enabled = bool(self.redis.ping())
        except Exception as exc:
            logger.warning("Redis short memory disabled: %s", exc)

    @staticmethod
    def recent_key(user_id: str, session_uuid: str) -> str:
        return f"agi:session:{user_id}:{session_uuid}:recent_messages"

    @staticmethod
    def draft_key(user_id: str, session_uuid: str, message_uuid: str) -> str:
        return f"agi:session:{user_id}:{session_uuid}:draft_stream:{message_uuid}"

    @staticmethod
    def drawing_preferences_key(user_id: str) -> str:
        return f"agi:user:{user_id}:drawing_preferences"

    @staticmethod
    def recall_cache_key(user_id: str, query_hash: str) -> str:
        return f"agi:memory:recall_cache:{user_id}:{query_hash}"

    def append_message(self, user_id: str, session_uuid: str, message: Dict[str, Any]) -> None:
        if not self.enabled:
            return
        key = self.recent_key(user_id, session_uuid)
        try:
            payload = json.dumps(message, ensure_ascii=False, default=str)
            pipe = self.redis.client.pipeline()
            pipe.rpush(key, payload)
            pipe.ltrim(key, -agi_settings.recent_message_limit, -1)
            pipe.expire(key, agi_settings.short_memory_ttl_seconds)
            pipe.execute()
        except Exception as exc:
            logger.warning("Failed to append Redis short memory: %s", exc)

    def get_recent_messages(self, user_id: str, session_uuid: str) -> List[Dict[str, Any]]:
        if not self.enabled:
            return []
        try:
            rows = self.redis.client.lrange(self.recent_key(user_id, session_uuid), 0, -1)
            result = []
            for item in rows:
                try:
                    result.append(json.loads(item))
                except json.JSONDecodeError:
                    logger.debug("Skipping invalid Redis memory row")
            return result
        except Exception as exc:
            logger.warning("Failed to read Redis short memory: %s", exc)
            return []

    def set_stream_draft(self, user_id: str, session_uuid: str, message_uuid: str, content: str) -> None:
        if not self.enabled:
            return
        try:
            self.redis.set(
                self.draft_key(user_id, session_uuid, message_uuid),
                content,
                ex=agi_settings.stream_draft_ttl_seconds,
            )
        except Exception as exc:
            logger.warning("Failed to write Redis stream draft: %s", exc)

    def get_stream_draft(self, user_id: str, session_uuid: str, message_uuid: str) -> Optional[str]:
        if not self.enabled:
            return None
        return self.redis.get(self.draft_key(user_id, session_uuid, message_uuid))

    def clear_stream_draft(self, user_id: str, session_uuid: str, message_uuid: str) -> None:
        if not self.enabled:
            return
        self.redis.delete(self.draft_key(user_id, session_uuid, message_uuid))

    def set_drawing_preferences(self, user_id: str, preferences: Dict[str, Any]) -> None:
        if not self.enabled:
            return
        self.redis.set(
            self.drawing_preferences_key(user_id),
            json.dumps(preferences, ensure_ascii=False, default=str),
            ex=agi_settings.drawing_preference_ttl_seconds,
        )

    def get_drawing_preferences(self, user_id: str) -> Dict[str, Any]:
        if not self.enabled:
            return {}
        raw = self.redis.get(self.drawing_preferences_key(user_id))
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    def clear_session(self, user_id: str, session_uuid: str) -> bool:
        if not self.enabled:
            return False
        return self.redis.delete(self.recent_key(user_id, session_uuid))

