import unittest

from AGI.skills.core.base import SkillContext, SkillResult, SkillSource
from AGI.skills.core.prompt_composer import SkillPromptComposer
from AGI.skills.core.registry import SkillRegistry
from AGI.skills.core.router import SkillRouter
from AGI.skills.defaults import build_default_skill_registry


class OnlineSkill:
    name = "online"
    display_name = "Online"
    description = "Online skill"
    risk_level = "low"
    enabled = True
    requires_online = True
    trigger_keywords = ("天气",)

    def run(self, context):
        return SkillResult(
            skill_name=self.name,
            title="Online Result",
            content="weather result",
            sources=[SkillSource(title="Source", url="https://example.com")],
        )


class LocalSkill:
    name = "local"
    display_name = "Local"
    description = "Local skill"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("计算",)

    def run(self, context):
        return SkillResult(skill_name=self.name, title="Local Result", content="calc result")


class ChatSkillIntegrationTest(unittest.TestCase):
    def test_router_skips_online_skill_when_online_search_is_disabled(self):
        registry = SkillRegistry()
        registry.register(OnlineSkill())
        registry.register(LocalSkill())

        selected = SkillRouter(registry).route(
            "帮我计算天气指数",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="帮我计算天气指数", is_online_search=False),
        )

        self.assertEqual(selected, ["local"])

    def test_prompt_composer_includes_skill_results_and_sources(self):
        prompt = SkillPromptComposer.format_skill_context(
            [
                SkillResult(
                    skill_name="news",
                    title="新闻检索",
                    content="找到 1 条新闻",
                    sources=[SkillSource(title="Example", url="https://example.com/news")],
                )
            ]
        )

        self.assertIn("已调用的知识生产 Skill", prompt)
        self.assertIn("找到 1 条新闻", prompt)
        self.assertIn("https://example.com/news", prompt)

    def test_news_request_with_source_link_text_does_not_trigger_webpage_reader(self):
        registry = build_default_skill_registry()

        selected = SkillRouter(registry).route(
            "整理1条最新AI新闻，附来源链接。",
            context=SkillContext(
                user_id="u1",
                session_uuid="s1",
                user_input="整理1条最新AI新闻，附来源链接。",
                is_online_search=True,
            ),
        )

        self.assertIn("news_research", selected)
        self.assertNotIn("webpage_reader", selected)


if __name__ == "__main__":
    unittest.main()
