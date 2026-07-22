import unittest

from AGI.providers.news_provider import NewsArticle
from AGI.skills.builtin.news_research_skill import NewsResearchSkill
from AGI.skills.core.base import SkillContext


class NewsResearchSkillTest(unittest.TestCase):
    def test_returns_articles_as_content_sources_and_data(self):
        class FakeNewsProvider:
            def search(self, query: str, limit: int = 6):
                return [
                    NewsArticle(
                        title="AI model ships new search feature",
                        url="https://example.com/ai-search",
                        source="Example",
                        published_at="Sun, 05 Jul 2026 10:00:00 GMT",
                        summary="New search feature released today.",
                    )
                ]

        skill = NewsResearchSkill(news_provider=FakeNewsProvider())

        result = skill.run(SkillContext(user_id="u1", session_uuid="s1", user_input="最新 AI 新闻"))

        self.assertTrue(result.success)
        self.assertIn("AI model ships new search feature", result.content)
        self.assertEqual(result.sources[0].url, "https://example.com/ai-search")
        self.assertEqual(result.data["articles"][0]["source"], "Example")

    def test_empty_articles_tells_model_not_to_invent(self):
        class EmptyNewsProvider:
            def search(self, query: str, limit: int = 6):
                return []

        skill = NewsResearchSkill(news_provider=EmptyNewsProvider())

        result = skill.run(SkillContext(user_id="u1", session_uuid="s1", user_input="最新新闻"))

        self.assertFalse(result.success)
        self.assertIn("没有抓取到", result.content)

    def test_provider_failure_is_a_failed_result(self):
        class FailingNewsProvider:
            def search(self, query: str, limit: int = 6):
                raise TimeoutError("feed timed out")

        result = NewsResearchSkill(news_provider=FailingNewsProvider()).run(
            SkillContext(user_id="u1", session_uuid="s1", user_input="最新新闻")
        )

        self.assertFalse(result.success)
        self.assertIn("不会使用模型旧知识", result.content)
        self.assertEqual(result.data["provider_errors"][0]["error_type"], "TimeoutError")


if __name__ == "__main__":
    unittest.main()
