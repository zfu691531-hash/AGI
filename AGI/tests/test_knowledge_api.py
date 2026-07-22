import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.dependencies import get_sophie_local_user_id
from Sophie.knowledge.schemas import KnowledgeChunkRead, KnowledgeDocumentRead


class FakeKnowledgeService:
    uploaded = None

    def list_bases(self, user_id):
        return []

    def upload_document(self, user_id, knowledge_base_id, filename, content, mime_type):
        self.uploaded = (user_id, knowledge_base_id, filename, content, mime_type)
        return KnowledgeDocumentRead(
            document_id="doc-1", knowledge_base_id=knowledge_base_id, filename=filename,
            mime_type=mime_type or "text/plain", size_bytes=len(content), enabled=True,
            lifecycle_status="active", ingestion_status="queued", ingestion_stage="uploaded",
            progress=0, current_revision=1,
        )

    def list_document_chunks(self, user_id, knowledge_base_id, document_id):
        return [KnowledgeChunkRead(
            chunk_id="chunk-1", chunk_index=0, content="可追溯内容", token_count=4,
            section_path="安装", index_version=2,
        )]


def client():
    from AGI.api.knowledge_router import get_knowledge_service, router

    service = FakeKnowledgeService()
    app = FastAPI()
    app.include_router(router, prefix="/agi")
    app.dependency_overrides[get_sophie_local_user_id] = lambda: "local-user"
    app.dependency_overrides[get_knowledge_service] = lambda: service
    return TestClient(app), service


def test_knowledge_upload_is_async_and_base64_is_validated():
    api, service = client()
    response = api.post("/agi/knowledge-bases/kb-1/documents", json={
        "filename": "guide.md", "mime_type": "text/markdown",
        "content_base64": base64.b64encode("# 安装".encode()).decode(),
    })
    assert response.status_code == 202
    assert response.json()["data"]["ingestion_status"] == "queued"
    assert service.uploaded[3] == "# 安装".encode()

    invalid = api.post("/agi/knowledge-bases/kb-1/documents", json={
        "filename": "guide.md", "content_base64": "not base64!",
    })
    assert invalid.status_code == 422
    assert invalid.json()["detail"] == "invalid_base64_content"


def test_knowledge_chunk_preview_is_scoped_under_base_and_document():
    api, _ = client()
    response = api.get("/agi/knowledge-bases/kb-1/documents/doc-1/chunks")
    assert response.status_code == 200
    assert response.json()["data"][0] == {
        "chunk_id": "chunk-1", "chunk_index": 0, "content": "可追溯内容",
        "token_count": 4, "page_number": None, "section_path": "安装", "index_version": 2,
    }


def test_knowledge_router_exposes_management_lifecycle():
    from AGI.api.router import router

    registered = {(method, route.path) for route in router.routes for method in route.methods}
    assert {
        ("POST", "/agi/knowledge-bases"),
        ("PATCH", "/agi/knowledge-bases/{knowledge_base_id}"),
        ("DELETE", "/agi/knowledge-bases/{knowledge_base_id}"),
        ("POST", "/agi/knowledge-bases/{knowledge_base_id}/documents"),
        ("GET", "/agi/knowledge-bases/{knowledge_base_id}/documents/{document_id}/chunks"),
        ("POST", "/agi/knowledge-bases/{knowledge_base_id}/documents/{document_id}/retry"),
    } <= registered
