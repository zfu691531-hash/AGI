import hashlib
import json
import mimetypes
import uuid
from datetime import datetime, timezone
from pathlib import Path

from AGI.models.db.agent import AGIAgentProfile
from AGI.models.db.knowledge import (
    AGIAgentKnowledgeBinding,
    AGIKnowledgeBase,
    AGIKnowledgeChunk,
    AGIKnowledgeDocument,
    AGIKnowledgeDocumentRevision,
    AGIKnowledgeIndexVersion,
    AGIKnowledgeIngestionJob,
)
from Sophie.knowledge.schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseRead,
    KnowledgeBaseUpdate,
    KnowledgeBindingRead,
    KnowledgeChunkRead,
    KnowledgeDocumentRead,
    KnowledgeSettings,
)
from Sophie.knowledge.storage import LocalKnowledgeStorage

SUPPORTED_SUFFIXES = {".txt", ".md", ".pdf", ".docx"}
MAX_DOCUMENT_BYTES = 30 * 1024 * 1024


def _iso(value) -> str | None:
    return value.isoformat() if value else None


class MySQLKnowledgeStore:
    def create_base(self, user_id: str, request: KnowledgeBaseCreate) -> AGIKnowledgeBase:
        row = AGIKnowledgeBase(
            user_id=user_id,
            name=request.name,
            description=request.description,
            settings_json=KnowledgeSettings().model_dump_json(),
        )
        if row.save() < 0:
            raise RuntimeError("knowledge_base_write_failed")
        return row

    def get_base(self, user_id: str, knowledge_base_id: str):
        return AGIKnowledgeBase.find_one_by(user_id=user_id, knowledge_base_id=knowledge_base_id)

    def list_bases(self, user_id: str):
        return [row for row in AGIKnowledgeBase.find_by(user_id=user_id, order_by="updated_at", order="DESC", limit=200) if row.lifecycle_status != "deleted"]

    def documents(self, user_id: str, knowledge_base_id: str, include_deleted: bool = False):
        rows = AGIKnowledgeDocument.find_by(
            user_id=user_id, knowledge_base_id=knowledge_base_id,
            order_by="created_at", order="DESC", limit=500,
        )
        return rows if include_deleted else [row for row in rows if row.lifecycle_status != "deleted"]

    def get_document(self, user_id: str, knowledge_base_id: str, document_id: str):
        return AGIKnowledgeDocument.find_one_by(
            user_id=user_id, knowledge_base_id=knowledge_base_id, document_id=document_id,
        )

    def bindings_for_base(self, user_id: str, knowledge_base_id: str):
        return AGIAgentKnowledgeBinding.find_by(user_id=user_id, knowledge_base_id=knowledge_base_id, limit=500)

    def bindings_for_agent(self, user_id: str, agent_id: str):
        return AGIAgentKnowledgeBinding.find_by(user_id=user_id, agent_id=agent_id, limit=500)


class KnowledgeService:
    def __init__(self, store: MySQLKnowledgeStore | None = None, storage: LocalKnowledgeStorage | None = None):
        self.store = store or MySQLKnowledgeStore()
        self.storage = storage or LocalKnowledgeStorage()

    def create_base(self, user_id: str, request: KnowledgeBaseCreate) -> KnowledgeBaseRead:
        return self._base_read(self.store.create_base(user_id, request), user_id)

    def list_bases(self, user_id: str) -> list[KnowledgeBaseRead]:
        return [self._base_read(row, user_id) for row in self.store.list_bases(user_id)]

    def get_base(self, user_id: str, knowledge_base_id: str) -> KnowledgeBaseRead:
        return self._base_read(self._require_base(user_id, knowledge_base_id), user_id)

    def update_base(self, user_id: str, knowledge_base_id: str, request: KnowledgeBaseUpdate) -> KnowledgeBaseRead:
        row = self._require_base(user_id, knowledge_base_id)
        changes = request.model_dump(exclude_none=True)
        if "enabled" in changes:
            changes["enabled"] = int(changes["enabled"])
        if changes and not row.update(**changes):
            raise RuntimeError("knowledge_base_update_failed")
        return self.get_base(user_id, knowledge_base_id)

    def delete_base(self, user_id: str, knowledge_base_id: str) -> None:
        row = self._require_base(user_id, knowledge_base_id)
        for document in self.store.documents(user_id, knowledge_base_id):
            self.delete_document(user_id, knowledge_base_id, document.document_id)
        for binding in self.store.bindings_for_base(user_id, knowledge_base_id):
            binding.update(enabled=0)
        if not row.update(enabled=0, lifecycle_status="deleted"):
            raise RuntimeError("knowledge_base_delete_failed")

    def upload_document(self, user_id: str, knowledge_base_id: str, filename: str, content: bytes, mime_type: str | None = None) -> KnowledgeDocumentRead:
        self._require_base(user_id, knowledge_base_id)
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise ValueError("unsupported_document_type")
        if not content:
            raise ValueError("empty_document")
        if len(content) > MAX_DOCUMENT_BYTES:
            raise ValueError("document_too_large")
        checksum = hashlib.sha256(content).hexdigest()
        duplicate = AGIKnowledgeDocument.find_one_by(knowledge_base_id=knowledge_base_id, checksum=checksum)
        if duplicate and duplicate.lifecycle_status != "deleted":
            raise ValueError("duplicate_document")
        document_id = uuid.uuid4().hex
        storage_ref, stored_checksum = self.storage.put(knowledge_base_id, document_id, filename, content)
        row = AGIKnowledgeDocument(
            document_id=document_id, knowledge_base_id=knowledge_base_id, user_id=user_id,
            filename=filename, mime_type=mime_type or mimetypes.guess_type(filename)[0] or "application/octet-stream",
            size_bytes=len(content), checksum=stored_checksum, storage_ref=storage_ref,
            metadata_json=json.dumps({"source": "local_upload"}, ensure_ascii=False),
        )
        try:
            if row.save() < 0:
                raise RuntimeError("knowledge_document_write_failed")
            if AGIKnowledgeDocumentRevision(
                document_id=document_id, revision_number=1, checksum=stored_checksum, storage_ref=storage_ref,
            ).save() < 0:
                raise RuntimeError("knowledge_revision_write_failed")
            if AGIKnowledgeIngestionJob(document_id=document_id, target_index_version=1).save() < 0:
                raise RuntimeError("knowledge_job_write_failed")
        except Exception:
            self.storage.delete(storage_ref)
            for revision in AGIKnowledgeDocumentRevision.find_by(document_id=document_id, limit=10):
                revision.delete()
            persisted = AGIKnowledgeDocument.find_one_by(document_id=document_id)
            if persisted:
                persisted.delete()
            raise
        return self._document_read(row)

    def list_documents(self, user_id: str, knowledge_base_id: str) -> list[KnowledgeDocumentRead]:
        self._require_base(user_id, knowledge_base_id)
        return [self._document_read(row) for row in self.store.documents(user_id, knowledge_base_id)]

    def list_document_chunks(self, user_id: str, knowledge_base_id: str, document_id: str) -> list[KnowledgeChunkRead]:
        document = self._require_document(user_id, knowledge_base_id, document_id)
        if document.active_index_version is None:
            return []
        rows = AGIKnowledgeChunk.find_by(
            document_id=document_id, index_version=document.active_index_version,
            order_by="chunk_index", order="ASC", limit=1000,
        )
        return [KnowledgeChunkRead(
            chunk_id=row.chunk_id, chunk_index=row.chunk_index, content=row.content,
            token_count=row.token_count, page_number=row.page_number,
            section_path=row.section_path, index_version=row.index_version,
        ) for row in rows]

    def set_document_enabled(self, user_id: str, knowledge_base_id: str, document_id: str, enabled: bool) -> KnowledgeDocumentRead:
        row = self._require_document(user_id, knowledge_base_id, document_id)
        lifecycle = "active" if enabled else "disabled"
        if not row.update(enabled=int(enabled), lifecycle_status=lifecycle):
            raise RuntimeError("knowledge_document_update_failed")
        return self._document_read(self._require_document(user_id, knowledge_base_id, document_id))

    def retry_document(self, user_id: str, knowledge_base_id: str, document_id: str) -> KnowledgeDocumentRead:
        row = self._require_document(user_id, knowledge_base_id, document_id)
        jobs = AGIKnowledgeIngestionJob.find_by(document_id=document_id, order_by="target_index_version", order="DESC", limit=1)
        target = (jobs[0].target_index_version if jobs else (row.active_index_version or 0)) + 1
        row.clear_ingestion_error()
        if not row.update(
            ingestion_status="queued", ingestion_stage="uploaded", progress=0,
        ):
            raise RuntimeError("knowledge_document_retry_failed")
        if AGIKnowledgeIngestionJob(document_id=document_id, target_index_version=target).save() < 0:
            raise RuntimeError("knowledge_job_write_failed")
        return self._document_read(self._require_document(user_id, knowledge_base_id, document_id))

    def delete_document(self, user_id: str, knowledge_base_id: str, document_id: str) -> None:
        row = self._require_document(user_id, knowledge_base_id, document_id)
        if not row.update(enabled=0, lifecycle_status="deleting"):
            raise RuntimeError("knowledge_document_delete_failed")
        # Make the document unreachable first, then remove vector content. If the
        # backend is down, keep `deleting` so the same DELETE request can retry.
        from AGI.models.vdb.knowledge_vector import AGIKnowledgeVector
        AGIKnowledgeVector()  # Ensure the isolated collection exists before delete.
        vector_delete = AGIKnowledgeVector.delete(f'document_id == "{AGIKnowledgeVector.escape(document_id)}"')
        if not vector_delete.get("success"):
            raise RuntimeError("knowledge_vector_delete_failed")
        self.storage.delete(row.storage_ref)
        for chunk in AGIKnowledgeChunk.find_by(document_id=document_id, limit=10000):
            chunk.delete()
        for revision in AGIKnowledgeDocumentRevision.find_by(document_id=document_id, limit=1000):
            revision.delete()
        for version in AGIKnowledgeIndexVersion.find_by(document_id=document_id, limit=1000):
            version.delete()
        for job in AGIKnowledgeIngestionJob.find_by(document_id=document_id, limit=1000):
            job.delete()
        if not row.update(
            lifecycle_status="deleted", deleted_at=datetime.now(timezone.utc).replace(tzinfo=None),
        ):
            raise RuntimeError("knowledge_document_delete_failed")

    def bind(self, user_id: str, agent_id: str, knowledge_base_id: str) -> KnowledgeBindingRead:
        self._require_base(user_id, knowledge_base_id)
        if AGIAgentProfile.find_one_by(agent_id=agent_id) is None:
            raise LookupError("agent_not_found")
        row = AGIAgentKnowledgeBinding.find_one_by(user_id=user_id, agent_id=agent_id, knowledge_base_id=knowledge_base_id)
        if row:
            if not row.update(enabled=1):
                raise RuntimeError("knowledge_binding_write_failed")
        else:
            row = AGIAgentKnowledgeBinding(user_id=user_id, agent_id=agent_id, knowledge_base_id=knowledge_base_id)
            if row.save() < 0:
                raise RuntimeError("knowledge_binding_write_failed")
        return self._binding_read(row)

    def unbind(self, user_id: str, agent_id: str, knowledge_base_id: str) -> None:
        row = AGIAgentKnowledgeBinding.find_one_by(user_id=user_id, agent_id=agent_id, knowledge_base_id=knowledge_base_id)
        if row and not row.update(enabled=0):
            raise RuntimeError("knowledge_binding_write_failed")

    def bindings_for_agent(self, user_id: str, agent_id: str) -> list[KnowledgeBindingRead]:
        return [self._binding_read(row) for row in self.store.bindings_for_agent(user_id, agent_id) if row.enabled]

    def _require_base(self, user_id: str, knowledge_base_id: str):
        row = self.store.get_base(user_id, knowledge_base_id)
        if row is None or row.lifecycle_status == "deleted":
            raise LookupError("knowledge_base_not_found")
        return row

    def _require_document(self, user_id: str, knowledge_base_id: str, document_id: str):
        row = self.store.get_document(user_id, knowledge_base_id, document_id)
        if row is None or row.lifecycle_status == "deleted":
            raise LookupError("knowledge_document_not_found")
        return row

    def _base_read(self, row, user_id: str) -> KnowledgeBaseRead:
        documents = self.store.documents(user_id, row.knowledge_base_id)
        bindings = [binding for binding in self.store.bindings_for_base(user_id, row.knowledge_base_id) if binding.enabled]
        return KnowledgeBaseRead(
            knowledge_base_id=row.knowledge_base_id, name=row.name, description=row.description,
            enabled=bool(row.enabled), settings=KnowledgeSettings.model_validate_json(row.settings_json),
            document_count=len(documents), ready_count=sum(item.ingestion_status == "ready" for item in documents),
            processing_count=sum(item.ingestion_status in {"queued", "running"} for item in documents),
            failed_count=sum(item.ingestion_status == "failed" for item in documents),
            bound_agent_ids=tuple(binding.agent_id for binding in bindings),
            created_at=_iso(row.created_at), updated_at=_iso(row.updated_at),
        )

    @staticmethod
    def _document_read(row) -> KnowledgeDocumentRead:
        return KnowledgeDocumentRead(
            document_id=row.document_id, knowledge_base_id=row.knowledge_base_id,
            filename=row.filename, mime_type=row.mime_type, size_bytes=row.size_bytes,
            enabled=bool(row.enabled), lifecycle_status=row.lifecycle_status,
            ingestion_status=row.ingestion_status, ingestion_stage=row.ingestion_stage,
            progress=row.progress, error_code=row.error_code, error_message=row.error_message,
            current_revision=row.current_revision, active_index_version=row.active_index_version,
            char_count=row.char_count, chunk_count=row.chunk_count,
            created_at=_iso(row.created_at), updated_at=_iso(row.updated_at),
        )

    @staticmethod
    def _binding_read(row) -> KnowledgeBindingRead:
        return KnowledgeBindingRead(
            binding_id=row.binding_id, agent_id=row.agent_id,
            knowledge_base_id=row.knowledge_base_id, enabled=bool(row.enabled),
        )
