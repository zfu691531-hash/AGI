import logging
from datetime import datetime
from typing import List
from zoneinfo import ZoneInfo

from AGI.config import agi_settings
from AGI.models.db.memory import AGIMemoryItem
from AGI.models.vdb.memory_vector import AGIMemoryVector
from AGI.providers.embedding_provider import QwenEmbeddingProvider

logger = logging.getLogger(__name__)


class AGIVectorService:
    def __init__(self, embedding_provider: QwenEmbeddingProvider = None):
        self.embedding_provider = embedding_provider or QwenEmbeddingProvider()

    @staticmethod
    def _escape_filter_value(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"')

    def sync_memory(self, memory: AGIMemoryItem) -> bool:
        try:
            embedding = self.embedding_provider.embed(memory.content)
            if not embedding:
                memory.update(vector_status="failed")
                return False

            try:
                AGIMemoryVector.delete(
                    f'memory_uuid == "{self._escape_filter_value(memory.memory_uuid)}"'
                )
            except Exception:
                logger.debug("No existing vector to delete for memory %s", memory.memory_uuid)

            AGIMemoryVector(
                memory_uuid=memory.memory_uuid or "",
                user_id=memory.user_id or "",
                session_uuid=memory.session_uuid or "",
                memory_type=memory.memory_type or "",
                source_id=memory.source_id or "",
                title=memory.title or "",
                content=memory.content or "",
                embedding=embedding,
            ).save()
            memory.update(vector_status="synced", embedded_at=datetime.now(ZoneInfo(agi_settings.timezone)))
            return True
        except Exception as exc:
            logger.warning("Failed to sync AGI memory vector: %s", exc, exc_info=True)
            try:
                memory.update(vector_status="failed")
            except Exception:
                pass
            return False

    def reindex_pending(self, limit: int = 100, user_id: str = None) -> int:
        items = AGIMemoryItem.pending_vector_items(limit=limit, user_id=user_id)
        if len(items) < limit:
            filters = {"vector_status": "failed"}
            if user_id:
                filters["user_id"] = user_id
            items.extend(
                AGIMemoryItem.find_by(
                    limit=limit - len(items),
                    order_by="created_at",
                    order="ASC",
                    **filters,
                )
            )
        synced = 0
        for item in items:
            if self.sync_memory(item):
                synced += 1
        return synced

    def recall(self, query: str, user_id: str, session_uuid: str = None, top_k: int = 8) -> List[dict]:
        try:
            embedding = self.embedding_provider.embed(query)
            if not embedding:
                return []
            return AGIMemoryVector.recall(
                query=query,
                embedding=embedding,
                user_id=user_id,
                session_uuid=session_uuid,
                limit=top_k,
            )
        except Exception as exc:
            logger.warning("AGI vector recall unavailable: %s", exc)
            return []
