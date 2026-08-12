import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from AGI.api.dependencies import get_sophie_local_admin_user_id, get_sophie_local_user_id
from AGI.models.schemas import ChatRequest
from AGI.services.chat_service import AGIChatService
from Base.Repository.base.connectionManager import ConnectionManager
from Sophie.observability.runtime_monitor import runtime_monitor
from AGI.api.hermes_runtime_router import router as hermes_runtime_router
from Sophie.runtime.hermes import (
    HermesRuntimeConfigurationError,
    create_hermes_runtime_from_environment,
)
from Sophie.settings.model_providers import (
    ModelProviderConfigurationError,
    ModelProviderSettingsService,
)
from Sophie.settings.schemas import (
    ModelProviderId,
    ModelProviderTestRequest,
    ModelProviderUpdate,
    SophieSettingsUpdate,
)
from Sophie.settings.service import MySQLSophieSettingsStore, SettingsStoreError, SophieSettingsService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sophie", tags=["Sophie"])
router.include_router(hermes_runtime_router)


def get_sophie_settings_service() -> SophieSettingsService:
    return SophieSettingsService(store=MySQLSophieSettingsStore())


def get_model_provider_settings_service() -> ModelProviderSettingsService:
    return ModelProviderSettingsService()


class SophieCommandRequest(BaseModel):
    text: str = Field(..., min_length=1)
    session_uuid: Optional[str] = None
    enable_voice_reply: bool = False
    voice: str = "default"


@router.get("/health")
def health():
    if not _database_is_ready():
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "module": "Sophie", "dependency": "mysql"},
        )
    return {"status": "ok", "module": "Sophie"}


def _database_is_ready() -> bool:
    return _connection_is_ready("agi") and _connection_is_ready("base_module")


def _connection_is_ready(key: str) -> bool:
    try:
        connection = ConnectionManager.get(key)
        rows = connection.execute("SELECT 1 AS ready", commit=False)
        if rows and rows[0].get("ready") == 1:
            return True
    except Exception:
        pass

    try:
        if key == "agi":
            from AGI.db.connection import register_agi_connection

            connection = register_agi_connection(force=True)
        else:
            from Base.Repository.register import register_base_module_connection

            connection = register_base_module_connection()
        rows = connection.execute("SELECT 1 AS ready", commit=False) if connection else []
        return bool(rows and rows[0].get("ready") == 1)
    except Exception:
        return False


@router.post("/commands")
def command(req: SophieCommandRequest, user_id: str = Depends(get_sophie_local_user_id)):
    runtime_monitor.record("api", "command.received", details={"has_session": bool(req.session_uuid)})
    try:
        data = AGIChatService().chat(
            user_id=user_id,
            req=ChatRequest(
                message=req.text,
                session_uuid=req.session_uuid,
                enable_voice_reply=req.enable_voice_reply,
                voice=req.voice,
            ),
        )
        runtime_monitor.record("api", "command.completed", status="success")
        return {"data": data}
    except Exception as exc:
        runtime_monitor.record("api", "command.failed", status="error", details={"error_type": type(exc).__name__})
        logger.exception("Sophie command failed")
        raise HTTPException(status_code=502, detail="Sophie 暂时无法完成这个请求。") from exc


@router.post("/wake")
def wake(user_id: str = Depends(get_sophie_local_user_id)):
    return {"data": {"state": "awake", "wake_phrase": "嘿，苏菲"}}


@router.get("/diagnostics")
def diagnostics(limit: int = 50, user_id: str = Depends(get_sophie_local_user_id)):
    return {
        "data": {
            "status": runtime_monitor.status(),
            "events": runtime_monitor.list_events(limit=limit),
        }
    }


@router.get("/runtime/hermes")
def hermes_runtime_status(user_id: str = Depends(get_sophie_local_user_id)):
    """Expose sanitized readiness without returning endpoints or credentials."""
    try:
        runtime = create_hermes_runtime_from_environment()
        if runtime is None:
            return {
                "data": {
                    "mode": "disabled",
                    "capabilities": {
                        "runtime_id": "hermes-agent",
                        "available": False,
                        "streaming": False,
                        "cancellation": False,
                        "approval": False,
                        "session_continuity": False,
                        "desktop_control": False,
                        "status": "unavailable",
                    },
                }
            }
        try:
            capabilities = runtime.inspect().model_dump(exclude={"contract_version"})
            return {"data": {"mode": runtime.config.mode, "capabilities": capabilities}}
        finally:
            runtime.close()
    except HermesRuntimeConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/settings")
def get_settings(
    user_id: str = Depends(get_sophie_local_user_id),
    service: SophieSettingsService = Depends(get_sophie_settings_service),
):
    return {"data": service.get(user_id).model_dump()}


@router.put("/settings")
def update_settings(
    request: SophieSettingsUpdate,
    user_id: str = Depends(get_sophie_local_user_id),
    service: SophieSettingsService = Depends(get_sophie_settings_service),
):
    try:
        return {"data": service.update_partial(user_id, request).model_dump()}
    except SettingsStoreError as exc:
        raise HTTPException(status_code=503, detail="设置保存失败，请稍后重试。") from exc


@router.get("/settings/model-providers")
def list_model_providers(
    user_id: str = Depends(get_sophie_local_admin_user_id),
    service: ModelProviderSettingsService = Depends(get_model_provider_settings_service),
):
    return {"data": [provider.model_dump() for provider in service.list()]}


@router.put("/settings/model-providers/{provider_id}")
def update_model_provider(
    provider_id: ModelProviderId,
    request: ModelProviderUpdate,
    user_id: str = Depends(get_sophie_local_admin_user_id),
    service: ModelProviderSettingsService = Depends(get_model_provider_settings_service),
):
    try:
        return {"data": service.update(provider_id, request).model_dump()}
    except ModelProviderConfigurationError as exc:
        if str(exc) == "provider_managed_by_process_environment":
            raise HTTPException(
                status_code=409,
                detail="此配置由启动进程环境管理，不能在页面中覆盖；请修改启动环境后重启 Sophie。",
            ) from exc
        if str(exc) == "provider_is_read_only":
            raise HTTPException(status_code=409, detail="此运行时配置当前为只读。") from exc
        raise HTTPException(status_code=422, detail="服务地址或模型名称无效。") from exc


@router.post("/settings/model-providers/{provider_id}/test")
def test_model_provider(
    provider_id: ModelProviderId,
    request: ModelProviderTestRequest,
    user_id: str = Depends(get_sophie_local_admin_user_id),
    service: ModelProviderSettingsService = Depends(get_model_provider_settings_service),
):
    return {"data": service.test(provider_id, request).model_dump()}
