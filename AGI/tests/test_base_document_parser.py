import unittest
from unittest.mock import patch

from Base.RicUtils.documentParser import detect_document_type, extract_document_text


class BaseDocumentParserTest(unittest.TestCase):
    def test_detects_file_type_from_extension(self):
        self.assertEqual(detect_document_type("notes.MD"), "md")
        self.assertEqual(detect_document_type("README"), "txt")

    def test_extracts_plain_text_bytes(self):
        text = extract_document_text("notes.txt", " hello\n".encode("utf-8"))

        self.assertEqual(text, "hello")

    def test_rejects_unsupported_document_type(self):
        with self.assertRaisesRegex(ValueError, "Unsupported document type: csv"):
            extract_document_text("table.csv", b"a,b")

    def test_docx_dependency_error_is_clear_when_missing(self):
        with patch.dict("sys.modules", {"docx": None}):
            with self.assertRaisesRegex(ValueError, "python-docx"):
                extract_document_text("report.docx", b"not-a-real-docx")


if __name__ == "__main__":
    unittest.main()
