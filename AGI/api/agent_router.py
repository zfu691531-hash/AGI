from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from AGI.agents.runtime import agent_runtime
from AGI.agents.schemas import AgentDraft
from AGI.agents.service import AgentService, MySQLAgentStore
from AGI.api.dependencies import get_sophie_local_user_id
from Sophie.knowledge.service import KnowledgeService


router = APIRouter(prefix="/agents", tags=["Sophie Agents"])


class AgentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


def get_agent_service() -> AgentService:
    return AgentService(MySQLAgentStore(), agent_runtime)


def get_knowledge_service() -> KnowledgeService:
    return KnowledgeService()


def _get_draft(service: AgentService, agent_id: str) -> AgentDraft:
    draft = service.store.get_draft(agent_id)
    if draft is None:
        raise HTTPException(404, "Agent not found")
    return draft


def _validate_component_references(service: AgentService, draft: AgentDraft) -> None:
    if service.component_version_conflict(draft):
        raise HTTPException(422, "component_version_conflict")
    requested = draft.prompt_version_ids + draft.skill_version_ids + draft.tool_version_ids + draft.mcp_tool_version_ids
    found = service.store.component_version_types(requested)
    invalid = (
        any(version_id not in found for version_id in requested)
        or any(found.get(version_id) != "prompt" for version_id in draft.prompt_version_ids)
        or any(found.get(version_id) != "skill" for version_id in draft.skill_version_ids)
        or any(found.get(version_id) != "tool" for version_id in draft.tool_version_ids)
        or any(found.get(version_id) != "mcp" for version_id in draft.mcp_tool_version_ids)
    )
    if invalid:
        raise HTTPException(422, "Invalid component version reference")


@router.get("")
def list_agents(user_id: str = Depends(get_sophie_local_user_id), service: AgentService = Depends(get_agent_service)):
    return {"data": [item.model_dump() for item in service.list_agents()]}


@router.post("")
def create_agent(request: AgentCreateRequest, user_id: str = Depends(get_sophie_local_user_id), service: AgentService = Depends(get_agent_service)):
    return {"data": service.create_draft(request.name).model_dump()}


@router.get("/{agent_id}")
def get_agent(agent_id: str, user_id: str = Depends(get_sophie_local_user_id), service: AgentService = Depends(get_agent_service)):
    return {"data": _get_draft(service, agent_id).model_dump()}


@router.put("/{agent_id}/draft")
def save_draft(agent_id: str, draft: AgentDraft, user_id: str = Depends(get_sophie_local_user_id), service: AgentService = Depends(get_agent_service)):
    _get_draft(service, agent_id)
    if draft.agent_id != agent_id:
        raise HTTPException(422, "Draft agent ID does not match path")
    _validate_component_references(service, draft)
    try:
        saved = service.save_draft(draft)
    except RuntimeError as exc:
        raise HTTPException(503, "Agent draft save failed") from exc
    return {"data": saved.model_dump()}


@router.post("/{agent_id}/test")
def test_draft(agent_id: str, user_id: str = Depends(get_sophie_local_user_id), service: AgentService = Depends(get_agent_service)):
    _get_draft(service, agent_id)
    result = service.test_draft(agent_id)
    if not result.ok and any(error["code"].startswith("component_version_") for error in result.errors):
        raise HTTPException(422, "Invalid component version reference")
    return {"data": result.model_dump()}


@router.post("/{agent_id}/publish")
def publish(agent_id: str, user_id: str = Depends(get_sophie_local_user_id), service: AgentService = Depends(get_agent_service)):
    _get_draft(service, agent_id)
    result = service.publish(agent_id)
    if not result.applied:
        raise HTTPException(409, result.error)
    return {"data": result.model_dump()}


@router.get("/{agent_id}/versions")
def versions(agent_id: str, user_id: str = Depends(get_sophie_local_user_id), service: AgentService = Depends(get_agent_service)):
    _get_draft(service, agent_id)
    return {"data": [item.model_dump() for item in service.store.versions_for(agent_id)]}


@router.post("/{agent_id}/rollback/{version_id}")
def rollback(agent_id: str, version_id: str, user_id: str = Depends(get_sophie_local_user_id), service: AgentService = Depends(get_agent_service)):
    _get_draft(service, agent_id)
    result = service.rollback(agent_id, version_id)
    if not result.applied:
        raise HTTPException(409, result.error)
    return {"data": result.model_dump()}


@router.get("/{agent_id}/knowledge-bases")
def list_agent_knowledge_bases(agent_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    return {"data": [item.model_dump() for item in service.bindings_for_agent(user_id, agent_id)]}


@router.put("/{agent_id}/knowledge-bases/{knowledge_base_id}")
def bind_agent_knowledge_base(agent_id: str, knowledge_base_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        return {"data": service.bind(user_id, agent_id, knowledge_base_id).model_dump()}
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.delete("/{agent_id}/knowledge-bases/{knowledge_base_id}")
def unbind_agent_knowledge_base(agent_id: str, knowledge_base_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        service.unbind(user_id, agent_id, knowledge_base_id)
        return {"data": {"deleted": True}}
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
