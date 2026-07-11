import unittest

from AGI.skills.builtin.research_brief_skill import ResearchBriefSkill
from AGI.skills.core.base import SkillContext


class ResearchBriefSkillTest(unittest.TestCase):
    def test_builds_brief_from_prior_skill_results(self):
        skill = ResearchBriefSkill()
        context = SkillContext(
            user_id="u1",
            session_uuid="s1",
            user_input="根据这些资料生成研究简报",
            metadata={
                "skill_results": [
                    {
                        "title": "新闻检索",
                        "content": "AI agents are becoming more capable.",
                        "sources": [{"title": "Example News", "url": "https://example.com/news"}],
                    },
                    {
                        "title": "网页阅读",
                        "content": "Browser automation projects focus on repeatable workflows.",
                        "sources": [{"title": "Example Page", "url": "https://example.com/page"}],
                    },
                ]
            },
        )

        result = skill.run(context)

        self.assertTrue(result.success)
        self.assertIn("研究简报材料", result.content)
        self.assertIn("AI agents", result.content)
        self.assertEqual(len(result.sources), 2)

    def test_returns_failed_result_without_materials(self):
        result = ResearchBriefSkill().run(
            SkillContext(user_id="u1", session_uuid="s1", user_input="生成研究简报")
        )

        self.assertFalse(result.success)
        self.assertIn("没有可整合的资料", result.content)


if __name__ == "__main__":
    unittest.main()
