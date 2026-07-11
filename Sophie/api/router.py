import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from AGI.api.dependencies import get_current_user_id
from AGI.models.schemas import ChatRequest
from AGI.services.chat_service import AGIChatService
from Base.Repository.base.connectionManager import ConnectionManager
from Sophie.observability.runtime_monitor import runtime_monitor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sophie", tags=["Sophie"])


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
def command(req: SophieCommandRequest, user_id: str = Depends(get_current_user_id)):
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
def wake(user_id: str = Depends(get_current_user_id)):
    return {"data": {"state": "awake", "wake_phrase": "嘿，苏菲"}}


@router.get("/diagnostics")
def diagnostics(limit: int = 50, user_id: str = Depends(get_current_user_id)):
    return {
        "data": {
            "status": runtime_monitor.status(),
            "events": runtime_monitor.list_events(limit=limit),
        }
    }
