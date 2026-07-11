import unittest
from unittest.mock import patch

from AGI.services.document_service import AGIDocumentService


class FakeChunk:
    def __init__(self, filename: str, content: str, session_uuid: str = "s1", chunk_index: int = 0):
        self.filename = filename
        self.content = content
        self.session_uuid = session_uuid
        self.chunk_index = chunk_index
        self.document_uuid = f"doc-{filename}"

    def to_dict(self):
        return {
            "document_uuid": self.document_uuid,
            "filename": self.filename,
            "content": self.content,
            "session_uuid": self.session_uuid,
            "chunk_index": self.chunk_index,
        }


class DocumentServiceTest(unittest.TestCase):
    def test_search_chunks_matches_filename_mentions(self):
        service = AGIDocumentService()
        chunks = [
            FakeChunk("README.md", "Project setup and AGI feature overview."),
            FakeChunk("other.md", "Unrelated content."),
        ]

        with patch("AGI.services.document_service.AGIDocumentChunk.find_by", return_value=chunks):
            result = service.search_chunks(user_id="u1", query="根据 README.md 总结核心结论", session_uuid="s1")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["filename"], "README.md")

    def test_search_chunks_returns_recent_session_chunks_for_uploaded_document_question(self):
        service = AGIDocumentService()
        chunks = [
            FakeChunk("meeting.docx", "Budget review and renovation plan.", session_uuid="s1"),
            FakeChunk("old.md", "Old note.", session_uuid="s2"),
        ]

        with patch("AGI.services.document_service.AGIDocumentChunk.find_by", return_value=chunks):
            result = service.search_chunks(user_id="u1", query="根据我上传的文档总结核心结论", session_uuid="s1")

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["filename"], "meeting.docx")

    def test_docx_dependency_error_is_clear_when_missing(self):
        service = AGIDocumentService()

        with patch.dict("sys.modules", {"docx": None}):
            with self.assertRaisesRegex(ValueError, "python-docx"):
                service.extract_text("report.docx", b"not-a-real-docx")


if __name__ == "__main__":
    unittest.main()
