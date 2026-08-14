import logging
import base64
from typing import Literal
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from AGI.api.dependencies import get_sophie_local_user_id
from AGI.api.agent_router import router as agent_router
from AGI.api.voice_router import router as voice_router
from AGI.api.registry_router import router as registry_router
from AGI.api.registry_assistant_router import router as registry_assistant_router
from AGI.api.knowledge_router import router as knowledge_router
from AGI.api.memory_router import router as cognitive_memory_router
from AGI.config import agi_settings
from AGI.models.db.drawing import AGIDrawingOutput
from AGI.models.db.message import AGIMessage
from AGI.models.db.cognitive_memory import AGIMemorySessionScope
from AGI.memory.service import CognitiveMemoryService
from AGI.models.db.skill import AGISkillRun
from AGI.models.schemas import (
    ChatRequest,
    DatasetImportRequest,
    DatasetJobCreateRequest,
    DocumentUploadRequest,
    DrawingRequest,
    NoteCreateRequest,
    ReindexRequest,
    SessionCreateRequest,
    TaskCreateRequest,
    TaskUpdateRequest,
)
from AGI.services.chat_service import AGIChatService
from AGI.services.capability_service import build_capabilities
from AGI.services.document_service import AGIDocumentService
from AGI.services.dataset_service import AGIDatasetService, DatasetImportError
from AGI.services.drawing_service import AGIDrawingService
from AGI.services.memory_service import AGIMemoryService
from AGI.services.note_service import AGINoteService
from AGI.services.session_service import AGISessionService
from AGI.services.task_service import AGITaskService, TaskTransitionError
from AGI.services.run_record_service import RunRecordService
from AGI.services.tool_gateway import tool_gateway
from AGI.registry.runtime import registry_runtime
from AGI.services.voice_input_service import VoiceInputError
from AGI.services.request_control_service import request_control_service
from AGI.skills.defaults import build_default_skill_registry

router = APIRouter(prefix="/agi", tags=["Sophie Compatibility"])
router.include_router(voice_router)
router.include_router(agent_router)
router.include_router(registry_router)
router.include_router(registry_assistant_router)
router.include_router(knowledge_router)
router.include_router(cognitive_memory_router)
logger = logging.getLogger(__name__)
AI_UNAVAILABLE_DETAIL = "AI service is unavailable. Check provider configuration or try again later."


class ToolConfirmationDecision(BaseModel):
    allow: bool


@router.get("/health")
def health():
    return {"status": "ok", "module": "Sophie", "compatibility_prefix": "/agi"}


@router.get("/capabilities")
def capabilities(user_id: str = Depends(get_sophie_local_user_id)):
    return {"data": build_capabilities()}


@router.get("/skills")
def list_skills(user_id: str = Depends(get_sophie_local_user_id)):
    return {"data": build_default_skill_registry().list_metadata()}


@router.get("/skills/runs")
def list_skill_runs(
    session_uuid: str,
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(100, ge=1, le=300),
    offset: int = Query(0, ge=0),
):
    runs = AGISkillRun.list_by_session(user_id=user_id, session_uuid=session_uuid, limit=limit, offset=offset)
    return {"data": [run.to_public_dict() for run in runs]}


@router.post("/documents/upload")
def upload_document(req: DocumentUploadRequest, user_id: str = Depends(get_sophie_local_user_id)):
    if req.content_base64:
        try:
            content = base64.b64decode(req.content_base64)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid base64 document content") from exc
    elif req.text is not None:
        content = req.text.encode("utf-8")
    else:
        raise HTTPException(status_code=400, detail="Document content is required")

    try:
        data = AGIDocumentService().ingest(
            user_id=user_id,
            filename=req.filename,
            content=content,
            session_uuid=req.session_uuid,
            title=req.title,
        )
        return {"data": data}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/documents")
def list_documents(
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return {"data": AGIDocumentService().list_documents(user_id=user_id, limit=limit, offset=offset)}


@router.get("/documents/{document_uuid}/chunks")
def list_document_chunks(
    document_uuid: str,
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(200, ge=1, le=500),
):
    return {"data": AGIDocumentService().list_chunks(user_id=user_id, document_uuid=document_uuid, limit=limit)}


@router.post("/datasets/import")
def import_dataset(req: DatasetImportRequest, user_id: str = Depends(get_sophie_local_user_id)):
    try:
        data = AGIDatasetService().import_dataset(
            user_id=user_id,
            name=req.name,
            description=req.description,
            purpose=req.purpose,
            source_type=req.source_type,
            source_uri=req.source_uri,
            data_format=req.data_format,
            content=req.content,
            tags=req.tags,
        )
    except DatasetImportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"data": data}


@router.get("/datasets")
def list_datasets(
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return {"data": AGIDatasetService().list_datasets(user_id=user_id, limit=limit, offset=offset)}


@router.get("/datasets/{dataset_uuid}")
def get_dataset(
    dataset_uuid: str,
    user_id: str = Depends(get_sophie_local_user_id),
    sample_limit: int = Query(50, ge=1, le=200),
    sample_offset: int = Query(0, ge=0),
):
    data = AGIDatasetService().get_dataset(
        user_id=user_id,
        dataset_uuid=dataset_uuid,
        sample_limit=sample_limit,
        sample_offset=sample_offset,
    )
    if data is None:
        raise HTTPException(status_code=404, detail="数据集不存在")
    return {"data": data}


@router.delete("/datasets/{dataset_uuid}")
def delete_dataset(dataset_uuid: str, user_id: str = Depends(get_sophie_local_user_id)):
    if not AGIDatasetService().delete_dataset(user_id=user_id, dataset_uuid=dataset_uuid):
        raise HTTPException(status_code=404, detail="数据集不存在")
    return {"data": {"deleted": True, "dataset_uuid": dataset_uuid}}


@router.post("/datasets/{dataset_uuid}/jobs")
def create_dataset_job(
    dataset_uuid: str,
    req: DatasetJobCreateRequest,
    user_id: str = Depends(get_sophie_local_user_id),
):
    try:
        data = AGIDatasetService().create_job(
            user_id=user_id,
            dataset_uuid=dataset_uuid,
            kind=req.kind,
            target_id=req.target_id,
            model=req.model,
            train_split=req.train_split,
            metric=req.metric,
        )
    except DatasetImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if data is None:
        raise HTTPException(status_code=404, detail="数据集不存在")
    return {"data": data}


@router.post("/notes")
def create_note(req: NoteCreateRequest, user_id: str = Depends(get_sophie_local_user_id)):
    return {
        "data": AGINoteService().create_note(
            user_id=user_id,
            title=req.title,
            content=req.content,
            session_uuid=req.session_uuid,
            message_uuid=req.message_uuid,
            source_type="manual",
        )
    }


@router.get("/notes")
def list_notes(
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return {"data": AGINoteService().list_notes(user_id=user_id, limit=limit, offset=offset)}


@router.post("/tasks")
def create_task(req: TaskCreateRequest, user_id: str = Depends(get_sophie_local_user_id)):
    return {
        "data": AGITaskService().create_task(
            user_id=user_id,
            title=req.title,
            session_uuid=req.session_uuid,
            source_text=req.source_text,
            next_step=req.next_step,
            due_at=req.due_at,
        )
    }


@router.get("/tasks")
def list_tasks(
    user_id: str = Depends(get_sophie_local_user_id),
    status: str = Query(None, pattern="^(pending_confirmation|in_progress|scheduled|completed|failed)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return {"data": AGITaskService().list_tasks(user_id=user_id, status=status, limit=limit, offset=offset)}


@router.patch("/tasks/{task_uuid}")
def update_task(task_uuid: str, req: TaskUpdateRequest, user_id: str = Depends(get_sophie_local_user_id)):
    try:
        data = AGITaskService().update_task(
            user_id=user_id,
            task_uuid=task_uuid,
            status=req.status,
            next_step=req.next_step,
            failure_reason=req.failure_reason,
            due_at=req.due_at,
        )
    except TaskTransitionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if data is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"data": data}


@router.post("/sessions")
def create_session(req: SessionCreateRequest, user_id: str = Depends(get_sophie_local_user_id)):
    session = AGISessionService().get_or_create(user_id=user_id, title=req.title, model_name=req.model_name)
    return {"data": session.to_dict()}


@router.get("/sessions")
def list_sessions(
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    sessions = AGISessionService().list_sessions(user_id=user_id, limit=limit, offset=offset)
    data = []
    for item in sessions:
        session = item.to_dict()
        scope = AGIMemorySessionScope.find_one_by(user_id=user_id, session_uuid=item.session_uuid)
        session["agent_id"] = scope.agent_id if scope else None
        data.append(session)
    return {"data": data}


@router.get("/sessions/{session_uuid}/messages")
def list_messages(
    session_uuid: str,
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(100, ge=1, le=300),
    offset: int = Query(0, ge=0),
):
    messages = AGIMessage.list_by_session(user_id=user_id, session_uuid=session_uuid, limit=limit, offset=offset)
    return {"data": [item.to_public_dict() for item in messages]}


@router.get("/messages/{message_uuid}")
def get_message(
    message_uuid: str,
    user_id: str = Depends(get_sophie_local_user_id),
):
    message = AGIMessage.find_one_by(user_id=user_id, message_uuid=message_uuid)
    if message is None:
        raise HTTPException(status_code=404, detail="message_not_found")
    return {"data": message.to_public_dict()}


@router.get("/runs")
def list_runs(
    status: Literal["success", "failed", "pending_confirmation"] | None = None,
    attention: bool | None = None,
    route: str | None = None,
    source: bool | None = None,
    steps: bool | None = None,
    session_uuid: str | None = None,
    q: str | None = Query(None, max_length=120),
    sort: Literal["attention", "newest", "oldest", "duration_desc"] = "attention",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user_id: str = Depends(get_sophie_local_user_id),
):
    page = RunRecordService().list_records(
        user_id,
        status=status,
        attention=attention,
        route=route,
        source=source,
        steps=steps,
        session_uuid=session_uuid,
        query=q,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return {"data": page}


@router.get("/runs/{message_uuid}")
def get_run(message_uuid: str, user_id: str = Depends(get_sophie_local_user_id)):
    record = RunRecordService().get_record(user_id, message_uuid)
    if record is None:
        raise HTTPException(status_code=404, detail="运行记录不存在或本次没有可用运行数据")
    return {"data": record}


@router.get("/tool-confirmations")
def pending_tool_confirmations(session_uuid: str | None = None, user_id: str = Depends(get_sophie_local_user_id)):
    return {"data": [{"confirmation_id": item.confirmation_id, "session_uuid": item.session_uuid,
                       "message_uuid": item.message_uuid, "summary": item.summary, "tool_name": item.tool_name,
                       "status": "pending"} for item in tool_gateway.list_pending(user_id, session_uuid)]}


@router.post("/tool-confirmations/{confirmation_id}/resolve")
def resolve_tool_confirmation(confirmation_id: str, decision: ToolConfirmationDecision,
                              user_id: str = Depends(get_sophie_local_user_id)):
    try:
        pending, result = tool_gateway.resolve(confirmation_id, user_id, decision.allow, registry_runtime.pin_request())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    runtime = {"route": result.route, "provider": result.provider, "model": None, "sources": result.sources,
               "steps": result.skill_runs, "registry": pending.registry_trace, **pending.agent_trace,
               **({"error": result.error_msg} if result.error_msg else {}),
               "tool_confirmation": {"confirmation_id": confirmation_id, "summary": pending.summary,
                                     "status": "approved" if decision.allow else "denied"}}
    message_status = "success" if result.success else "failed"
    row = AGIMessage.find_one_by(message_uuid=pending.message_uuid, user_id=user_id)
    if row:
        row.update(content=result.answer, status=message_status, metadata_json=json.dumps(runtime, ensure_ascii=False))
    return {"data": {"message_uuid": pending.message_uuid, "session_uuid": pending.session_uuid,
                      "answer": result.answer, "status": message_status, "runtime": runtime}}


@router.post("/chat")
def chat(req: ChatRequest, user_id: str = Depends(get_sophie_local_user_id)):
    try:
        return {"data": AGIChatService().chat(user_id=user_id, req=req)}
    except VoiceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        if str(exc) in ("agent_not_published", "component_version_missing"):
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        logger.exception("AGI chat request failed")
        raise HTTPException(status_code=502, detail=AI_UNAVAILABLE_DETAIL) from exc
    except Exception as exc:
        logger.exception("AGI chat request failed")
        raise HTTPException(status_code=502, detail=AI_UNAVAILABLE_DETAIL) from exc


@router.post("/chat/stream")
def stream_chat(req: ChatRequest, user_id: str = Depends(get_sophie_local_user_id)):
    generator = AGIChatService().stream_chat(user_id=user_id, req=req)
    return StreamingResponse(generator, media_type="text/event-stream")


@router.post("/requests/{request_id}/cancel")
def cancel_request(request_id: str, user_id: str = Depends(get_sophie_local_user_id)):
    return {"data": request_control_service.cancel(request_id)}


@router.post("/drawings")
def create_drawing(req: DrawingRequest, user_id: str = Depends(get_sophie_local_user_id)):
    if not agi_settings.enable_drawing:
        raise HTTPException(
            status_code=503,
            detail="绘画功能未启用。当前 Qwen Image 调用尚未通过本地验证，需设置 AGI_ENABLE_DRAWING=true 后再开放。",
        )
    try:
        return {"data": AGIDrawingService().create_drawing(user_id=user_id, req=req)}
    except Exception as exc:
        logger.exception("AGI drawing request failed")
        raise HTTPException(status_code=502, detail=AI_UNAVAILABLE_DETAIL) from exc


@router.get("/drawings")
def list_drawings(
    session_uuid: str = None,
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(50, ge=1, le=200),
):
    tasks = AGIDrawingService().list_drawings(user_id=user_id, session_uuid=session_uuid, limit=limit)
    data = []
    for task in tasks:
        task_dict = task.to_dict()
        outputs = AGIDrawingOutput.find_by(task_uuid=task.task_uuid, limit=20, order_by="created_at", order="ASC")
        task_dict["outputs"] = [item.to_dict() for item in outputs]
        data.append(task_dict)
    return {"data": data}


@router.post("/memory/reindex")
def reindex_memory(req: ReindexRequest, user_id: str = Depends(get_sophie_local_user_id)):
    # Preserve the old URL while making the cognitive index coordinator the
    # only writable index path.  ``agi_memory_items`` is migration/read-only.
    processed = CognitiveMemoryService().indexer.retry_pending(limit=req.limit)
    return {"data": {"processed": processed, "legacy_store": "read_only"}}


@router.get("/memory/short-term/{session_uuid}")
def get_short_memory(session_uuid: str, user_id: str = Depends(get_sophie_local_user_id)):
    store = AGIMemoryService().redis_store
    return {"data": store.get_recent_messages(user_id, session_uuid)}


@router.delete("/memory/short-term/{session_uuid}")
def clear_short_memory(session_uuid: str, user_id: str = Depends(get_sophie_local_user_id)):
    store = AGIMemoryService().redis_store
    return {"data": {"cleared": store.clear_session(user_id, session_uuid)}}


@router.get("/memory/recall")
def recall_memory(
    query: str = Query(..., min_length=1),
    session_uuid: str = None,
    user_id: str = Depends(get_sophie_local_user_id),
    limit: int = Query(8, ge=1, le=30),
):
    scope = AGIMemorySessionScope.find_one_by(user_id=user_id, session_uuid=session_uuid) if session_uuid else None
    items, trace = CognitiveMemoryService().recall(
        user_id, query, scope.agent_id if scope else None, limit=limit,
    )
    return {"data": [item.model_dump() for item in items], "trace": trace, "legacy_store": "read_only"}
