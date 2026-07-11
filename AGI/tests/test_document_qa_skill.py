import unittest

from AGI.skills.builtin.document_qa_skill import DocumentQASkill
from AGI.skills.core.base import SkillContext


class FakeDocumentService:
    def __init__(self, chunks):
        self.chunks = chunks

    def search_chunks(self, user_id: str, query: str, session_uuid=None, limit: int = 5):
        return self.chunks


class DocumentQASkillTest(unittest.TestCase):
    def test_builds_document_context_with_sources(self):
        skill = DocumentQASkill(
            document_service=FakeDocumentService(
                [
                    {
                        "document_uuid": "d1",
                        "filename": "paper.md",
                        "chunk_index": 0,
                        "content": "The core conclusion is that skill traces improve reliability.",
                    }
                ]
            )
        )

        result = skill.run(
            SkillContext(user_id="u1", session_uuid="s1", user_input="根据文档总结核心结论")
        )

        self.assertTrue(result.success)
        self.assertIn("skill traces improve reliability", result.content)
        self.assertEqual(result.sources[0].source_type, "document")

    def test_returns_failed_result_when_no_chunks_found(self):
        skill = DocumentQASkill(document_service=FakeDocumentService([]))

        result = skill.run(SkillContext(user_id="u1", session_uuid="s1", user_input="根据文档回答"))

        self.assertFalse(result.success)
        self.assertIn("没有找到相关文档片段", result.content)


if __name__ == "__main__":
    unittest.main()
