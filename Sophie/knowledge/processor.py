import hashlib
import io
import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from AGI.models.db.knowledge import AGIKnowledgeChunk, AGIKnowledgeDocument, AGIKnowledgeIndexVersion, AGIKnowledgeIngestionJob
from AGI.models.vdb.knowledge_vector import AGIKnowledgeVector
from AGI.providers.embedding_provider import configured_embedding_provider, embed_in_batches
from Base.RicUtils.documentParser import extract_document_text
from Sophie.knowledge.storage import LocalKnowledgeStorage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParsedChunk:
    content: str
    page_number: int | None = None
    section_path: str | None = None


class StructureAwareChunker:
    def __init__(self, target_chars: int = 1400, overlap_chars: int = 180):
        self.target_chars = target_chars
        self.overlap_chars = overlap_chars

    def split(self, text: str) -> list[ParsedChunk]:
        text = re.sub(r"\r\n?", "\n", text or "").strip()
        if not text:
            return []
        sections: list[tuple[str | None, str]] = []
        heading: str | None = None
        buffer: list[str] = []
        for line in text.splitlines():
            if re.match(r"^#{1,6}\s+\S", line):
                if buffer:
                    sections.append((heading, "\n".join(buffer).strip()))
                heading, buffer = line.lstrip("# ").strip(), []
            else:
                buffer.append(line)
        if buffer:
            sections.append((heading, "\n".join(buffer).strip()))
        chunks: list[ParsedChunk] = []
        for section, body in sections:
            paragraphs = [item.strip() for item in re.split(r"\n\s*\n", body) if item.strip()]
            current = ""
            for paragraph in paragraphs:
                candidate = f"{current}\n\n{paragraph}".strip()
                if current and len(candidate) > self.target_chars:
                    chunks.append(ParsedChunk(current, section_path=section))
                    current = f"{current[-self.overlap_chars:]}\n\n{paragraph}".strip()
                else:
                    current = candidate
            if current:
                chunks.append(ParsedChunk(current, section_path=section))
        return chunks


class KnowledgeProcessor:
    def __init__(self, storage=None, embedding_provider=None, chunker=None, vector_model=AGIKnowledgeVector):
        self.storage = storage or LocalKnowledgeStorage()
        self.embedding_provider = embedding_provider or configured_embedding_provider()
        self.chunker = chunker or StructureAwareChunker()
        self.vector_model = vector_model

    def process(self, document_id: str, target_index_version: int) -> bool:
        document = AGIKnowledgeDocument.find_one_by(document_id=document_id)
        if document is None or document.lifecycle_status == "deleted":
            return False
        job = AGIKnowledgeIngestionJob.find_one_by(document_id=document_id, target_index_version=target_index_version)
        index_record = AGIKnowledgeIndexVersion.find_one_by(document_id=document_id, index_version=target_index_version)
        try:
            if index_record is None:
                index_record = AGIKnowledgeIndexVersion(document_id=document_id, index_version=target_index_version)
                if index_record.save() < 0:
                    raise RuntimeError("index_version_write_failed")
            if job:
                job.update(status="running", attempt=job.attempt + 1, started_at=datetime.now(timezone.utc).replace(tzinfo=None))
            self._clear_target_version(document_id, target_index_version)
            document.clear_ingestion_error()
            document.update(ingestion_status="running", ingestion_stage="parsing", progress=10)
            content = self.storage.read(document.storage_ref)
            parsed = self._parse_chunks(document.filename, content)
            text = "\n\n".join(item.content for item in parsed)
            if not text.strip():
                code = "ocr_required" if document.filename.lower().endswith(".pdf") else "empty_document_text"
                raise ValueError(code)
            document.update(ingestion_stage="chunking", progress=35)
            chunks = parsed
            if not chunks:
                raise ValueError("empty_document_chunks")
            saved: list[AGIKnowledgeChunk] = []
            for index, chunk in enumerate(chunks):
                row = AGIKnowledgeChunk(
                    document_id=document.document_id, knowledge_base_id=document.knowledge_base_id,
                    user_id=document.user_id, document_revision=document.current_revision,
                    index_version=target_index_version, chunk_index=index, content=chunk.content,
                    content_hash=hashlib.sha256(chunk.content.encode()).hexdigest(),
                    token_count=max(1, len(chunk.content) // 4), page_number=chunk.page_number,
                    section_path=chunk.section_path,
                    metadata_json=json.dumps({"parser": "base-document-parser-v1", "chunker": "structure-aware-v1"}),
                )
                if row.save() < 0:
                    raise RuntimeError("chunk_write_failed")
                saved.append(row)
            document.update(ingestion_stage="embedding", progress=55)
            embeddings = embed_in_batches(self.embedding_provider, [chunk.content for chunk in saved])
            document.update(progress=75)
            document.update(ingestion_stage="indexing", progress=75)
            vector_rows = []
            for chunk, embedding in zip(saved, embeddings):
                current = AGIKnowledgeDocument.find_one_by(document_id=document_id)
                if current is None or current.lifecycle_status != "active":
                    raise RuntimeError("document_not_active")
                vector_rows.append(self.vector_model(
                    chunk_id=chunk.chunk_id, document_id=document.document_id,
                    knowledge_base_id=document.knowledge_base_id, user_id=document.user_id,
                    index_version=target_index_version, filename=document.filename,
                    page_number=chunk.page_number or 0, section_path=chunk.section_path or "",
                    content=chunk.content, embedding=embedding,
                ))
            indexed = self.vector_model.batch_insert(vector_rows)
            if not indexed or indexed.get("success") is False or indexed.get("insert_count") != len(vector_rows):
                raise RuntimeError("vector_index_write_failed")
            for index, chunk in enumerate(saved):
                if not chunk.update(vector_status="synced"):
                    raise RuntimeError("vector_index_write_failed")
                document.update(progress=75 + int(15 * (index + 1) / len(saved)))
            current = AGIKnowledgeDocument.find_one_by(document_id=document_id)
            if current is None or current.lifecycle_status != "active":
                raise RuntimeError("document_not_active")
            document.update(
                ingestion_status="ready", ingestion_stage="finalizing", progress=100,
                active_index_version=target_index_version, char_count=len(text), chunk_count=len(saved),
            )
            document.clear_ingestion_error()
            index_record.update(
                status="active", chunk_count=len(saved),
                activated_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
            if job:
                job.update(
                    status="succeeded", lease_until=None, next_retry_at=None,
                    finished_at=datetime.now(timezone.utc).replace(tzinfo=None),
                )
            return True
        except Exception as exc:
            code = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else "document_processing_failed"
            logger.warning("Knowledge document %s processing failed: %s", document_id, exc, exc_info=True)
            document.update(ingestion_status="failed", progress=0, error_code=code[:64], error_message=self._message(code))
            if job:
                job.update(
                    status="failed", error_code=code[:64], lease_until=None,
                    finished_at=datetime.now(timezone.utc).replace(tzinfo=None),
                )
            if index_record:
                index_record.update(status="failed")
            self._clear_target_version(document_id, target_index_version)
            return False

    def _clear_target_version(self, document_id: str, index_version: int) -> None:
        for chunk in AGIKnowledgeChunk.find_by(
            document_id=document_id, index_version=index_version, limit=10000,
        ):
            chunk.delete()
        try:
            escaped = self.vector_model.escape(document_id)
            self.vector_model.delete(f'document_id == "{escaped}" and index_version == {int(index_version)}')
        except Exception:
            # A vector backend outage should not prevent parsing/embedding retries;
            # the immutable version filter prevents partial rows becoming active.
            pass

    def _parse_chunks(self, filename: str, content: bytes) -> list[ParsedChunk]:
        if filename.lower().endswith(".pdf"):
            import PyPDF2
            reader = PyPDF2.PdfReader(io.BytesIO(content))
            chunks: list[ParsedChunk] = []
            for page_number, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                chunks.extend(ParsedChunk(item.content, page_number=page_number, section_path=item.section_path) for item in self.chunker.split(page_text))
            return chunks
        return self.chunker.split(extract_document_text(filename, content))

    @staticmethod
    def _message(code: str) -> str:
        messages = {
            "ocr_required": "这份 PDF 没有可提取文本，首期需要先进行 OCR。",
            "empty_document_text": "文档中没有可用于检索的文本。",
            "empty_document_chunks": "文档未能生成有效片段。",
            "embedding_dimension_mismatch": "Embedding 模型维度与当前索引不一致，请重新配置后重试。",
        }
        return messages.get(code, "处理文档时发生错误，请检查本机解析与 Embedding 服务后重试。")
