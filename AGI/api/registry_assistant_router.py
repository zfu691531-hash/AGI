from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from AGI.api.dependencies import get_sophie_local_user_id
from AGI.api.registry_router import get_registry_service
from AGI.registry.assistant import RegistryAssistantService, RegistryPageContext
from AGI.registry.service import RegistryService

router = APIRouter(prefix="/registry/assistant", tags=["Sophie Registry Assistant"])


class RegistryAssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    page_context: RegistryPageContext


def get_registry_assistant(service: RegistryService = Depends(get_registry_service)) -> RegistryAssistantService:
    return RegistryAssistantService(service)


@router.post("/draft")
def assist_draft(request: RegistryAssistantRequest, user_id: str = Depends(get_sophie_local_user_id), assistant: RegistryAssistantService = Depends(get_registry_assistant)):
    try:
        return {"data": assistant.apply(request.message, request.page_context).model_dump()}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, "Sophie 已生成建议，但草稿暂时无法保存，请重试。") from exc
