from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MemoryScope = Literal["sophie_global", "agent_private"]
MemoryStatus = Literal["active", "disabled", "superseded", "deleted"]


class MemoryRecord(BaseModel):
    memory_id: str
    user_id: str
    scope: MemoryScope
    agent_id: str | None = None
    level: int = Field(ge=0, le=4)
    memory_type: str
    title: str = ""
    content: str
    status: MemoryStatus = "active"
    importance: float = Field(default=.5, ge=0, le=1)
    confidence: float = Field(default=.5, ge=0, le=1)
    source_session_id: str | None = None
    source_message_id: str | None = None
    revision: int = 1
    created_at: str | None = None
    updated_at: str | None = None
    index_state: dict[str, str] = Field(default_factory=dict)


class MemoryCreate(BaseModel):
    scope: MemoryScope = "sophie_global"
    agent_id: str | None = None
    level: int = Field(default=1, ge=0, le=4)
    memory_type: str = Field(default="episodic", max_length=30)
    title: str = Field(default="", max_length=255)
    content: str = Field(min_length=1, max_length=12000)
    importance: float = Field(default=.5, ge=0, le=1)
    confidence: float = Field(default=.5, ge=0, le=1)
    source_session_id: str | None = None
    source_message_id: str | None = None


class MemoryUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    content: str | None = Field(default=None, min_length=1, max_length=12000)
    memory_type: str | None = Field(default=None, max_length=30)
    level: int | None = Field(default=None, ge=0, le=4)
    status: Literal["active", "disabled"] | None = None
    importance: float | None = Field(default=None, ge=0, le=1)


class MemoryProposal(BaseModel):
    proposal_id: str
    user_id: str
    agent_id: str | None = None
    proposed_content: str
    proposed_title: str = ""
    proposed_type: str = "episodic"
    proposed_level: int = 1
    source_message_id: str | None = None
    confidence: float = .5
    status: Literal["pending", "confirmed", "rejected", "expired"] = "pending"
    confirmed_memory_id: str | None = None
    created_at: str | None = None


class MemoryGrant(BaseModel):
    agent_id: str
    category: str
    enabled: bool = True


class ProposalDecision(BaseModel):
    accept: bool
    edited_content: str | None = Field(default=None, min_length=1, max_length=12000)


class RecallRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    agent_id: str | None = None
    mode: Literal["quick", "deep"] = "quick"
    limit: int = Field(default=8, ge=1, le=30)


class DreamRequest(BaseModel):
    agent_id: str | None = None
    limit: int = Field(default=50, ge=2, le=200)


class AnswerFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["success", "correction"]
