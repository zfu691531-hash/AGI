from typing import Any, Literal

from pydantic import BaseModel, Field


RegistryComponentType = Literal["prompt", "model", "provider", "router", "tool", "skill", "mcp", "trace", "storage"]
RegistryOrigin = Literal["system", "user"]


class RegistryComponentDraft(BaseModel):
    component_id: str = Field(min_length=1, max_length=100)
    component_type: RegistryComponentType
    origin: RegistryOrigin
    name: str = Field(min_length=1, max_length=200)
    config: dict[str, Any]


class RegistryComponentCreate(BaseModel):
    component_type: Literal["prompt", "skill", "tool", "mcp"]
    name: str = Field(min_length=1, max_length=200)


class RegistryComponentVersion(RegistryComponentDraft):
    version_id: str
    version_number: int


class RegistrySnapshot(BaseModel):
    snapshot_id: str
    components: tuple[RegistryComponentDraft, ...]
    component_versions: dict[str, str] = Field(default_factory=dict)


class RequestScope(BaseModel):
    route: str
    provider: str | None = None
    model: str | None = None
    task: str | None = None
    skill: str | None = None
    agent: str | None = None


class PromptComposition(BaseModel):
    prompt_ids: tuple[str, ...]
    content: str


class RegistryValidationError(BaseModel):
    code: str
    message: str
