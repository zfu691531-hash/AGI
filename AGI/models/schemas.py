from typing import Any, Dict, List, Literal, Optional
from datetime import datetime

from pydantic import BaseModel, Field, PrivateAttr, model_validator


class SessionCreateRequest(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    model_name: Optional[str] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    input_type: Literal["text", "voice_transcript", "realtime_voice"] = "text"
    voice_input_id: Optional[str] = Field(None, max_length=64)
    client_request_id: Optional[str] = Field(None, max_length=64)
    agent_id: Optional[str] = Field(None, max_length=100)
    memory_mode: Literal["auto", "quick", "deep"] = "auto"
    session_uuid: Optional[str] = None
    model_type: str = "qwen"
    model_name: Optional[str] = None
    provider_name: str = "qwen"
    is_thinking: bool = False
    is_online_search: bool = False
    enable_voice_reply: bool = False
    voice: str = "default"
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    location_denied: bool = False
    _resolved_input_trace: Optional[Dict[str, Any]] = PrivateAttr(default=None)

    @model_validator(mode="after")
    def validate_input_source(self):
        if self.input_type == "voice_transcript" and not self.voice_input_id:
            raise ValueError("voice_input_id is required for voice_transcript")
        return self


class DrawingRequest(BaseModel):
    prompt: str = Field(..., min_length=1)
    session_uuid: Optional[str] = None
    size: str = "1024*1024"
    n: int = Field(1, ge=1, le=4)


class ReindexRequest(BaseModel):
    limit: int = Field(100, ge=1, le=1000)


class DocumentUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    content_base64: Optional[str] = None
    text: Optional[str] = None
    session_uuid: Optional[str] = None
    title: Optional[str] = Field(None, max_length=255)


class NoteCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    session_uuid: Optional[str] = None
    message_uuid: Optional[str] = None


class TaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    session_uuid: Optional[str] = None
    source_text: Optional[str] = None
    next_step: Optional[str] = Field(None, max_length=500)
    due_at: Optional[datetime] = None


class TaskUpdateRequest(BaseModel):
    status: Literal["pending_confirmation", "in_progress", "scheduled", "completed", "failed", "dismissed"]
    next_step: Optional[str] = Field(None, max_length=500)
    failure_reason: Optional[str] = Field(None, max_length=1000)
    due_at: Optional[datetime] = None


class DatasetImportRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=2000)
    purpose: Literal["fine_tuning", "evaluation", "both"] = "both"
    source_type: Literal["manual", "file", "huggingface", "github", "url"] = "manual"
    source_uri: Optional[str] = Field(None, max_length=2000)
    data_format: Optional[Literal["jsonl", "json", "csv"]] = None
    content: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class DatasetJobCreateRequest(BaseModel):
    kind: Literal["fine_tuning", "agent_evaluation"]
    target_id: Optional[str] = Field(None, max_length=255)
    model: Optional[str] = Field(None, max_length=255)
    train_split: float = Field(0.9, gt=0.0, lt=1.0)
    metric: Optional[str] = Field(None, max_length=100)


class ShortMemoryMessage(BaseModel):
    role: str
    content: str
    message_uuid: Optional[str] = None
    created_at: Optional[str] = None
    content_type: str = "text"


class ChatResponse(BaseModel):
    session_uuid: str
    answer: str
    message_uuid: Optional[str] = None
    recalled_memories: List[Dict[str, Any]] = []
    online_sources: List[Dict[str, Any]] = []
    sources: List[Dict[str, Any]] = []
    skill_runs: List[Dict[str, Any]] = []
    notes_created: List[Dict[str, Any]] = []
    document_refs: List[Dict[str, Any]] = []
