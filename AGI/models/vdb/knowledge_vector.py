from typing import ClassVar, List

from pydantic import Field

from Base.Repository.base.baseVDB import BaseVDBModel


class AGIKnowledgeVector(BaseVDBModel):
    collection_alias: ClassVar[str] = "agi_knowledge_vectors"
    description: ClassVar[str] = "Sophie RAG knowledge chunks; isolated from memory"

    id: int = Field(default=0, json_schema_extra={"is_primary": True, "auto_id": True})
    chunk_id: str = Field(default="", json_schema_extra={"max_length": 64})
    document_id: str = Field(default="", json_schema_extra={"max_length": 64})
    knowledge_base_id: str = Field(default="", json_schema_extra={"max_length": 64})
    user_id: str = Field(default="", json_schema_extra={"max_length": 64})
    index_version: int = 0
    filename: str = Field(default="", json_schema_extra={"max_length": 512})
    page_number: int = 0
    section_path: str = Field(default="", json_schema_extra={"max_length": 512})
    content: str = Field(default="", json_schema_extra={"enable_match": True, "enable_analyzer": True, "max_length": 65535})
    embedding: List[float] = Field(default_factory=list, json_schema_extra={"dim": 1024})
    content_sparse: List[float] = Field(default_factory=list, json_schema_extra={"is_sparse_vector": True, "bm25_source_field": "content"})

    @staticmethod
    def escape(value: str) -> str:
        return value.replace("\\", "\\\\").replace('"', '\\"')

    @classmethod
    def hybrid_recall(cls, query: str, embedding: List[float], user_id: str, knowledge_base_ids: tuple[str, ...], limit: int):
        quoted = ", ".join(f'"{cls.escape(item)}"' for item in knowledge_base_ids)
        filter_expr = f'user_id == "{cls.escape(user_id)}" and knowledge_base_id in [{quoted}]'
        return cls.hybrid_search(
            queries=[
                {"data": embedding, "field": "embedding", "type": "dense", "params": {"metric_type": "COSINE", "params": {"nprobe": 10}}},
                {"data": [query], "field": "content_sparse", "type": "sparse", "params": {"metric_type": "BM25", "params": {}}},
            ],
            limit=limit,
            filter_expr=filter_expr,
            weights=[0.65, 0.35],
            consistency_level="Session",
            output_fields=["chunk_id", "document_id", "knowledge_base_id", "index_version", "filename", "page_number", "section_path", "content"],
        )
