import json
import logging
import os
import re
from typing import List, Optional

from Base.RicUtils.documentParser import (
    detect_document_type,
    extract_document_text,
    extract_docx_text,
    extract_pdf_text,
)
from AGI.models.db.document import AGIDocument, AGIDocumentChunk

logger = logging.getLogger(__name__)


class AGIDocumentService:
    def __init__(self, chunk_chars: int = 1200, chunk_overlap: int = 160):
        self.chunk_chars = chunk_chars
        self.chunk_overlap = chunk_overlap

    def ingest(
        self,
        user_id: str,
        filename: str,
        content: bytes,
        session_uuid: Optional[str] = None,
        title: Optional[str] = None,
    ) -> dict:
        text = self.extract_text(filename, content)
        chunks = self.chunk_text(text)
        file_type = self.file_type(filename)
        document = AGIDocument(
            user_id=user_id,
            session_uuid=session_uuid,
            filename=filename,
            file_type=file_type,
            title=title or self._title_from_text(filename, text),
            status="ready",
            char_count=len(text),
            chunk_count=len(chunks),
            metadata_json=json.dumps({"ingest": "json_upload"}, ensure_ascii=False),
        )
        document.save()

        saved_chunks = []
        for idx, chunk in enumerate(chunks):
            item = AGIDocumentChunk(
                document_uuid=document.document_uuid,
                user_id=user_id,
                session_uuid=session_uuid,
                filename=filename,
                chunk_index=idx,
                content=chunk,
                token_estimate=max(1, len(chunk) // 4),
                metadata_json=json.dumps({"file_type": file_type}, ensure_ascii=False),
            )
            item.save()
            saved_chunks.append(item.to_dict())

        data = document.to_dict()
        data["chunks"] = saved_chunks
        return data

    def extract_text(self, filename: str, content: bytes) -> str:
        return extract_document_text(filename, content)

    def chunk_text(self, text: str) -> List[str]:
        normalized = re.sub(r"\n{3,}", "\n\n", (text or "").strip())
        if not normalized:
            return []
        chunks: list[str] = []
        start = 0
        while start < len(normalized):
            end = min(len(normalized), start + self.chunk_chars)
            chunks.append(normalized[start:end])
            if end == len(normalized):
                break
            start = max(end - self.chunk_overlap, start + 1)
        return chunks

    def list_documents(self, user_id: str, limit: int = 50, offset: int = 0) -> list[dict]:
        return [item.to_dict() for item in AGIDocument.list_by_user(user_id=user_id, limit=limit, offset=offset)]

    def list_chunks(self, user_id: str, document_uuid: str, limit: int = 200) -> list[dict]:
        return [
            item.to_dict()
            for item in AGIDocumentChunk.list_by_document(user_id=user_id, document_uuid=document_uuid, limit=limit)
        ]

    def search_chunks(self, user_id: str, query: str, session_uuid: Optional[str] = None, limit: int = 5) -> list[dict]:
        candidates = AGIDocumentChunk.find_by(user_id=user_id, limit=200, order_by="created_at", order="DESC")
        query_text = query or ""
        query_lower = query_text.lower()
        terms = self._query_terms(query_lower)
        asks_uploaded_document = self._asks_uploaded_document(query_text)
        scored = []
        for chunk in candidates:
            if session_uuid and chunk.session_uuid and chunk.session_uuid != session_uuid:
                continue
            item = chunk.to_dict()
            content_lower = (item.get("content") or "").lower()
            filename_lower = (item.get("filename") or "").lower()
            score = self._filename_score(filename_lower, query_lower)
            score += sum(content_lower.count(term) for term in terms)
            if score > 0 and session_uuid and item.get("session_uuid") == session_uuid:
                score += 2
            if score == 0 and asks_uploaded_document and session_uuid and item.get("session_uuid") == session_uuid:
                score = 1
            if score == 0:
                continue
            item["score"] = score
            scored.append(item)
        scored.sort(key=lambda item: item.get("score", 0), reverse=True)
        return scored[:limit]

    @staticmethod
    def file_type(filename: str) -> str:
        return detect_document_type(filename)

    @staticmethod
    def _query_terms(query_lower: str) -> list[str]:
        terms = [term for term in re.split(r"[^\w\u4e00-\u9fff]+", query_lower) if len(term) >= 2]
        stop_words = {
            "根据",
            "上传",
            "文档",
            "文件",
            "总结",
            "核心",
            "结论",
            "回答",
            "一下",
            "我的",
            "我上传的文档",
        }
        return [term for term in terms if term not in stop_words]

    @staticmethod
    def _asks_uploaded_document(query: str) -> bool:
        markers = ("上传的文档", "上传文档", "上传的文件", "这个文档", "这份文档", "文档总结", "根据文档")
        return any(marker in (query or "") for marker in markers)

    @staticmethod
    def _filename_score(filename_lower: str, query_lower: str) -> int:
        if not filename_lower:
            return 0
        score = 0
        if filename_lower in query_lower:
            score += 100
        stem, _ = os.path.splitext(filename_lower)
        if stem and len(stem) >= 2 and stem in query_lower:
            score += 40
        return score

    @staticmethod
    def _title_from_text(filename: str, text: str) -> str:
        first_line = next((line.strip("# ").strip() for line in text.splitlines() if line.strip()), "")
        return (first_line or filename)[:255]

    @staticmethod
    def _extract_pdf(content: bytes) -> str:
        return extract_pdf_text(content)

    @staticmethod
    def _extract_docx(content: bytes) -> str:
        return extract_docx_text(content)
