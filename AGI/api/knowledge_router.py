import base64

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from AGI.api.dependencies import get_sophie_local_user_id
from Sophie.knowledge.schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseUpdate,
    KnowledgeDocumentUpdate,
    RetrievalTestRequest,
)
from Sophie.knowledge.service import KnowledgeService

router = APIRouter(prefix="/knowledge-bases", tags=["Sophie Knowledge"])


class KnowledgeUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1)
    mime_type: str | None = Field(default=None, max_length=100)


def get_knowledge_service() -> KnowledgeService:
    return KnowledgeService()


def _translate(exc: Exception):
    if isinstance(exc, LookupError):
        raise HTTPException(404, str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(422, str(exc)) from exc
    if isinstance(exc, RuntimeError):
        raise HTTPException(503, str(exc)) from exc
    raise exc


@router.get("")
def list_knowledge_bases(user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    return {"data": [item.model_dump() for item in service.list_bases(user_id)]}


@router.post("", status_code=201)
def create_knowledge_base(request: KnowledgeBaseCreate, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        return {"data": service.create_base(user_id, request).model_dump()}
    except Exception as exc:
        _translate(exc)


@router.get("/{knowledge_base_id}")
def get_knowledge_base(knowledge_base_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        return {"data": service.get_base(user_id, knowledge_base_id).model_dump()}
    except Exception as exc:
        _translate(exc)


@router.patch("/{knowledge_base_id}")
def update_knowledge_base(knowledge_base_id: str, request: KnowledgeBaseUpdate, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        return {"data": service.update_base(user_id, knowledge_base_id, request).model_dump()}
    except Exception as exc:
        _translate(exc)


@router.delete("/{knowledge_base_id}")
def delete_knowledge_base(knowledge_base_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        service.delete_base(user_id, knowledge_base_id)
        return {"data": {"deleted": True}}
    except Exception as exc:
        _translate(exc)


@router.get("/{knowledge_base_id}/documents")
def list_knowledge_documents(knowledge_base_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        return {"data": [item.model_dump() for item in service.list_documents(user_id, knowledge_base_id)]}
    except Exception as exc:
        _translate(exc)


@router.get("/{knowledge_base_id}/documents/{document_id}/chunks")
def list_knowledge_document_chunks(knowledge_base_id: str, document_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        return {"data": [item.model_dump() for item in service.list_document_chunks(user_id, knowledge_base_id, document_id)]}
    except Exception as exc:
        _translate(exc)


@router.post("/{knowledge_base_id}/documents", status_code=202)
def upload_knowledge_document(knowledge_base_id: str, request: KnowledgeUploadRequest, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        content = base64.b64decode(request.content_base64, validate=True)
        result = service.upload_document(user_id, knowledge_base_id, request.filename, content, request.mime_type)
        return {"data": result.model_dump()}
    except Exception as exc:
        _translate(exc if not isinstance(exc, base64.binascii.Error) else ValueError("invalid_base64_content"))


@router.patch("/{knowledge_base_id}/documents/{document_id}")
def update_knowledge_document(knowledge_base_id: str, document_id: str, request: KnowledgeDocumentUpdate, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        return {"data": service.set_document_enabled(user_id, knowledge_base_id, document_id, request.enabled).model_dump()}
    except Exception as exc:
        _translate(exc)


@router.post("/{knowledge_base_id}/documents/{document_id}/retry", status_code=202)
def retry_knowledge_document(knowledge_base_id: str, document_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        return {"data": service.retry_document(user_id, knowledge_base_id, document_id).model_dump()}
    except Exception as exc:
        _translate(exc)


@router.delete("/{knowledge_base_id}/documents/{document_id}")
def delete_knowledge_document(knowledge_base_id: str, document_id: str, user_id: str = Depends(get_sophie_local_user_id), service: KnowledgeService = Depends(get_knowledge_service)):
    try:
        service.delete_document(user_id, knowledge_base_id, document_id)
        return {"data": {"deleted": True}}
    except Exception as exc:
        _translate(exc)


@router.post("/{knowledge_base_id}/retrieval-test")
def retrieval_test(knowledge_base_id: str, request: RetrievalTestRequest, user_id: str = Depends(get_sophie_local_user_id)):
    from Sophie.knowledge.retrieval import KnowledgeRetriever
    try:
        result = KnowledgeRetriever().retrieve_for_bases(user_id, (knowledge_base_id,), request.query, request.top_k)
        return {"data": result.model_dump()}
    except Exception as exc:
        _translate(exc)
