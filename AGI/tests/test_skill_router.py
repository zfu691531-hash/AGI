import unittest

from AGI.skills.core.base import SkillContext, SkillResult
from AGI.skills.core.registry import SkillRegistry
from AGI.skills.core.router import SkillRouter


class OnlineNewsSkill:
    name = "online_news"
    display_name = "Online News"
    description = "Fetch news"
    risk_level = "low"
    enabled = True
    requires_online = True
    trigger_keywords = ("新闻", "news")

    def run(self, context: SkillContext) -> SkillResult:
        return SkillResult(skill_name=self.name, title=self.display_name, content="news")


class OnlinePageSkill:
    name = "webpage_reader"
    display_name = "Web Page"
    description = "Read page"
    risk_level = "low"
    enabled = True
    requires_online = True
    trigger_keywords = ("http://", "https://", "网页")

    def run(self, context: SkillContext) -> SkillResult:
        return SkillResult(skill_name=self.name, title=self.display_name, content="page")


class LocalSkill:
    name = "local"
    display_name = "Local"
    description = "Local skill"
    risk_level = "low"
    enabled = True
    trigger_keywords = ("本地",)

    def run(self, context: SkillContext) -> SkillResult:
        return SkillResult(skill_name=self.name, title=self.display_name, content="local")


class SkillRouterTest(unittest.TestCase):
    def build_router(self):
        registry = SkillRegistry()
        registry.register(OnlineNewsSkill())
        registry.register(OnlinePageSkill())
        registry.register(LocalSkill())
        return SkillRouter(registry)

    def test_routes_explicit_news_intent_without_online_toggle(self):
        router = self.build_router()

        selected = router.route(
            "今天的新闻整理给我",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="今天的新闻整理给我"),
        )

        self.assertIn("online_news", selected)

    def test_routes_explicit_url_without_online_toggle(self):
        router = self.build_router()

        selected = router.route(
            "总结这个网页：https://example.com/article",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="总结这个网页：https://example.com/article"),
        )

        self.assertIn("webpage_reader", selected)

    def test_skips_online_skill_without_explicit_online_intent(self):
        router = self.build_router()

        selected = router.route(
            "本地记录一下",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="本地记录一下"),
        )

        self.assertEqual(selected, ["local"])


if __name__ == "__main__":
    unittest.main()
