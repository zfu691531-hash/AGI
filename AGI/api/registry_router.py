from fastapi import APIRouter, Depends, HTTPException

from AGI.api.dependencies import get_sophie_local_user_id
from AGI.registry.runtime import registry_runtime
from AGI.registry.schemas import RegistryComponentCreate, RegistryComponentDraft
from AGI.registry.service import MySQLRegistryStore, RegistryService

router = APIRouter(prefix="/registry", tags=["Sophie Registry"])


def get_registry_service() -> RegistryService:
    service = RegistryService(MySQLRegistryStore(), registry_runtime)
    service.ensure_initial_drafts()
    return service


@router.get("/components")
def list_components(user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    return {"data": [item.model_dump() for item in service.list_components()]}


@router.post("/components")
def create_component(request: RegistryComponentCreate, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    return {"data": service.create_user_draft(request.component_type, request.name).model_dump()}


@router.get("/components/{component_id}")
def get_component(component_id: str, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    item = service.get_draft(component_id) or next((x for x in service.get_current_snapshot().components if x.component_id == component_id), None)
    if item is None:
        raise HTTPException(404, "Registry component not found")
    return {"data": item.model_dump()}


@router.put("/components/{component_id}/draft")
def save_draft(component_id: str, draft: RegistryComponentDraft, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    if draft.component_id != component_id or draft.origin == "system":
        raise HTTPException(422, "Only matching user components can be edited")
    try:
        return {"data": service.save_draft(draft).model_dump()}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, "草稿保存失败，请重试。") from exc


@router.post("/components/{component_id}/test")
def test_draft(component_id: str, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    return {"data": service.test_draft(component_id)}


@router.get("/components/{component_id}/test-runs")
def test_runs(component_id: str, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    return {"data": service.list_test_runs(component_id)}


@router.post("/components/{component_id}/copy")
def copy_component(component_id: str, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    copied = service.copy_system_component(component_id)
    if copied is None:
        raise HTTPException(404, "System component not found")
    return {"data": copied.model_dump()}


@router.post("/components/{component_id}/publish")
def publish(component_id: str, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    result = service.publish(component_id)
    if not result.applied:
        raise HTTPException(409, result.error)
    return {"data": {"applied": True, "snapshot": result.snapshot.model_dump(), "version": result.version.model_dump()}}


@router.get("/components/{component_id}/versions")
def versions(component_id: str, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    return {"data": [item.model_dump() for item in service.list_versions(component_id)]}


@router.get("/components/{component_id}/diff")
def version_diff(component_id: str, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    return {"data": service.version_diffs(component_id)}


@router.post("/components/{component_id}/rollback/{version_id}")
def rollback(component_id: str, version_id: str, user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    result = service.rollback(component_id, version_id)
    if not result.applied:
        raise HTTPException(409, result.error)
    return {"data": {"applied": True, "snapshot": result.snapshot.model_dump(), "version": result.version.model_dump()}}


@router.get("/current-snapshot")
def current_snapshot(user_id: str = Depends(get_sophie_local_user_id), service: RegistryService = Depends(get_registry_service)):
    return {"data": service.get_current_snapshot().model_dump()}
