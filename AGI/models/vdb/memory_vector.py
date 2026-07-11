import logging
from typing import ClassVar, List

from pydantic import Field

from AGI.config import agi_settings
from Base.Repository.base.baseVDB import BaseVDBModel

logger = logging.getLogger(__name__)


class AGIMemoryVector(BaseVDBModel):
    collection_alias: ClassVar[str] = "agi_memory_vectors"
    description: ClassVar[str] = "AGI semantic long-term memory"

    id: int = Field(
        default=0,
        json_schema_extra={
            "is_primary": True,
            "auto_id": True,
        },
    )
    memory_uuid: str = Field(default="", json_schema_extra={"max_length": 64})
    user_id: str = Field(default="", json_schema_extra={"max_length": 64})
    session_uuid: str = Field(default="", json_schema_extra={"max_length": 64})
    memory_type: str = Field(default="", json_schema_extra={"max_length": 30})
    source_id: str = Field(default="", json_schema_extra={"max_length": 64})
    title: str = Field(default="", json_schema_extra={"max_length": 512})
    content: str = Field(
        default="",
        json_schema_extra={
            "enable_match": True,
            "enable_analyzer": True,
            "max_length": 65535,
        },
    )
    embedding: List[float] = Field(
        default_factory=list,
        json_schema_extra={"dim": 1024},
    )
    content_sparse: List[float] = Field(
        default_factory=list,
        json_schema_extra={
            "is_sparse_vector": True,
            "bm25_source_field": "content",
        },
    )

    @staticmethod
    def _escape_filter_value(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"')

    @classmethod
    def recall(
        cls,
        query: str,
        embedding: List[float],
        user_id: str,
        session_uuid: str = None,
        limit: int = None,
    ):
        filters = [f'user_id == "{cls._escape_filter_value(user_id)}"']
        if session_uuid:
            filters.append(f'session_uuid == "{cls._escape_filter_value(session_uuid)}"')
        filter_expr = " and ".join(filters)

        return cls.hybrid_search(
            queries=[
                {
                    "data": embedding,
                    "field": "embedding",
                    "type": "dense",
                    "params": {"metric_type": "COSINE", "params": {"nprobe": 10}},
                },
                {
                    "data": [query],
                    "field": "content_sparse",
                    "type": "sparse",
                    "params": {"metric_type": "BM25", "params": {}},
                },
            ],
            limit=limit or agi_settings.recall_top_k,
            filter_expr=filter_expr,
            weights=[0.7, 0.3],
            output_fields=[
                "memory_uuid",
                "user_id",
                "session_uuid",
                "memory_type",
                "source_id",
                "title",
                "content",
            ],
        )

