import unittest

from AGI.services.document_service import AGIDocumentService


class DocumentIngestServiceTest(unittest.TestCase):
    def test_extracts_text_from_plain_text_bytes(self):
        service = AGIDocumentService()

        text = service.extract_text("notes.md", "# Title\n\nImportant AI assistant notes.".encode("utf-8"))

        self.assertIn("Important AI assistant notes", text)

    def test_chunks_text_with_overlap(self):
        service = AGIDocumentService(chunk_chars=20, chunk_overlap=5)

        chunks = service.chunk_text("abcdefghijklmnopqrstuvwxyz")

        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0], "abcdefghijklmnopqrst")
        self.assertTrue(chunks[1].startswith("pqrst"))


if __name__ == "__main__":
    unittest.main()
