from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class KnowledgeSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parser_profile: str = "general-v1"
    chunker_profile: str = "structure-aware-v1"
    embedding_profile: str = "provider-default-v1"
    retrieval_profile: str = "hybrid-rerank-v1"


class KnowledgeBaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class KnowledgeBaseRead(KnowledgeBaseCreate):
    knowledge_base_id: str
    enabled: bool = True
    settings: KnowledgeSettings = KnowledgeSettings()
    document_count: int = 0
    ready_count: int = 0
    processing_count: int = 0
    failed_count: int = 0
    bound_agent_ids: tuple[str, ...] = ()
    created_at: str | None = None
    updated_at: str | None = None


class KnowledgeBaseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None


class KnowledgeDocumentRead(BaseModel):
    document_id: str
    knowledge_base_id: str
    filename: str
    mime_type: str
    size_bytes: int
    enabled: bool
    lifecycle_status: Literal["active", "disabled", "deleting", "deleted"]
    ingestion_status: Literal["queued", "running", "ready", "failed"]
    ingestion_stage: str
    progress: int
    error_code: str | None = None
    error_message: str | None = None
    current_revision: int
    active_index_version: int | None = None
    char_count: int = 0
    chunk_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class KnowledgeDocumentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


class KnowledgeChunkRead(BaseModel):
    chunk_id: str
    chunk_index: int
    content: str
    token_count: int
    page_number: int | None = None
    section_path: str | None = None
    index_version: int


class KnowledgeBindingRead(BaseModel):
    binding_id: str
    agent_id: str
    knowledge_base_id: str
    enabled: bool


class RetrievalTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=6, ge=1, le=20)


class KnowledgeCitation(BaseModel):
    citation_id: str
    knowledge_base_id: str
    document_id: str
    document_revision: int
    index_version: int
    chunk_id: str
    filename: str
    content: str
    page_number: int | None = None
    section_path: str | None = None
    score: float
    dense_score: float | None = None
    sparse_score: float | None = None
    rerank_score: float | None = None


class KnowledgeAuthorizationSummary(BaseModel):
    """The per-turn knowledge grant snapshot, safe to retain in a run trace.

    Knowledge bindings are deliberately runtime authorizations rather than an
    attribute copied into an Agent version.  This summary therefore describes
    exactly the scope that was resolved immediately before retrieval, without
    including document contents or user identifiers.
    """

    version: Literal["knowledge-grant-v1"] = "knowledge-grant-v1"
    agent_id: str
    bound_base_ids: tuple[str, ...] = ()
    eligible_base_ids: tuple[str, ...] = ()
    binding_ids: tuple[str, ...] = ()
    rejected: dict[str, int] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    query: str
    citations: tuple[KnowledgeCitation, ...]
    degraded: bool = False
    degradation_reason: str | None = None
    authorization: KnowledgeAuthorizationSummary | None = None
