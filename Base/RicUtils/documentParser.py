import io
import os
from typing import Union


DocumentContent = Union[bytes, str]


def detect_document_type(filename: str) -> str:
    ext = os.path.splitext(filename or "")[1].lower().lstrip(".")
    return ext or "txt"


def extract_document_text(filename: str, content: DocumentContent) -> str:
    file_type = detect_document_type(filename)
    if file_type in {"txt", "md"}:
        return _decode_text(content).strip()
    if file_type == "pdf":
        return extract_pdf_text(content)
    if file_type == "docx":
        return extract_docx_text(content)
    raise ValueError(f"Unsupported document type: {file_type}")


def extract_pdf_text(content: DocumentContent) -> str:
    try:
        import PyPDF2
    except Exception as exc:
        raise ValueError("PDF parsing dependency is unavailable. Install PyPDF2 to enable PDF upload.") from exc

    reader = PyPDF2.PdfReader(io.BytesIO(_ensure_bytes(content)))
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


def extract_docx_text(content: DocumentContent) -> str:
    try:
        from docx import Document
    except Exception as exc:
        raise ValueError("DOCX parsing dependency is unavailable. Install python-docx to enable DOCX upload.") from exc

    doc = Document(io.BytesIO(_ensure_bytes(content)))
    return "\n".join(paragraph.text for paragraph in doc.paragraphs if paragraph.text).strip()


def _decode_text(content: DocumentContent) -> str:
    if isinstance(content, str):
        return content
    return content.decode("utf-8", errors="replace")


def _ensure_bytes(content: DocumentContent) -> bytes:
    if isinstance(content, bytes):
        return content
    return content.encode("utf-8")
