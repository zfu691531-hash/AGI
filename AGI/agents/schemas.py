from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AgentPersonality(BaseModel):
    instructions: str = Field(min_length=1, max_length=8000)
    tone: str = Field(default="balanced", max_length=50)
    answer_density: Literal["brief", "balanced", "detailed"] = "balanced"


class AgentModelPolicy(BaseModel):
    route_preference: Literal["auto", "local", "cloud"] = "auto"


class AgentDraft(BaseModel):
    agent_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,99}$")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    avatar: str = Field(default="bot", max_length=50)
    status: Literal["draft", "published", "archived"] = "draft"
    personality: AgentPersonality
    model_policy: AgentModelPolicy = AgentModelPolicy()
    prompt_version_ids: tuple[str, ...] = ()
    skill_version_ids: tuple[str, ...] = ()
    test_cases: tuple[str, ...] = Field(min_length=1, max_length=20)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class AgentVersion(AgentDraft):
    model_config = ConfigDict(frozen=True)
    version_id: str
    version_number: int = Field(ge=1)
    component_versions: dict[str, str]
    published_at: str


class AgentTestResult(BaseModel):
    ok: bool
    errors: tuple[dict[str, str], ...] = ()
    checked_component_versions: tuple[str, ...] = ()


class AgentPublishResult(BaseModel):
    applied: bool
    version: AgentVersion | None = None
    error: str | None = None


class AgentSummary(BaseModel):
    agent_id: str
    name: str
    description: str
    avatar: str
    status: Literal["draft", "published", "archived"]
    current_version_id: str | None = None
