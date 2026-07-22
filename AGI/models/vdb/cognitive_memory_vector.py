from typing import ClassVar, List

from pydantic import Field

from Base.Repository.base.baseVDB import BaseVDBModel


class AGICognitiveMemoryVector(BaseVDBModel):
    collection_alias: ClassVar[str] = "sophie_memory_vectors_v1"
    description: ClassVar[str] = "Scoped Sophie and Agent cognitive memory"
    id: int = Field(default=0, json_schema_extra={"is_primary": True, "auto_id": True})
    memory_id: str = Field(default="", json_schema_extra={"max_length": 64})
    revision: int = 1
    user_id: str = Field(default="", json_schema_extra={"max_length": 64})
    scope: str = Field(default="", json_schema_extra={"max_length": 24})
    agent_id: str = Field(default="", json_schema_extra={"max_length": 100})
    memory_type: str = Field(default="", json_schema_extra={"max_length": 30})
    level: int = 1
    title: str = Field(default="", json_schema_extra={"max_length": 512})
    content: str = Field(default="", json_schema_extra={"enable_match": True, "enable_analyzer": True, "max_length": 65535})
    embedding: List[float] = Field(default_factory=list, json_schema_extra={"dim": 1024})
    content_sparse: List[float] = Field(default_factory=list, json_schema_extra={"is_sparse_vector": True, "bm25_source_field": "content"})

    @staticmethod
    def esc(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"')

    @classmethod
    def scoped_search(cls, query: str, embedding: list[float], user_id: str, agent_id: str | None, categories: tuple[str, ...], limit: int):
        private = f'(scope == "agent_private" and agent_id == "{cls.esc(agent_id or "")}")' if agent_id else ""
        global_part = 'scope == "sophie_global"'
        if agent_id:
            if not categories:
                global_part = ""
            else:
                values = ",".join(f'"{cls.esc(item)}"' for item in categories)
                global_part = f'(scope == "sophie_global" and memory_type in [{values}])'
        scopes = " or ".join(item for item in (private, global_part) if item)
        expr = f'user_id == "{cls.esc(user_id)}" and ({scopes})'
        return cls.hybrid_search(
            queries=[
                {"data": embedding, "field": "embedding", "type": "dense", "params": {"metric_type": "COSINE", "params": {"nprobe": 10}}},
                {"data": [query], "field": "content_sparse", "type": "sparse", "params": {"metric_type": "BM25", "params": {}}},
            ], limit=limit, filter_expr=expr, weights=[.65, .35],
            output_fields=["memory_id", "revision", "scope", "agent_id", "memory_type", "level", "title", "content"],
        )
