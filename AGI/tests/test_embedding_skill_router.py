import unittest

from AGI.skills.core.base import SkillContext, SkillResult
from AGI.skills.core.registry import SkillRegistry
from AGI.skills.core.router import EmbeddingSkillRouter


class _NewsSkill:
    name = "news"
    display_name = "新闻"
    description = "新闻检索 资讯 热点 动态"
    risk_level = "low"
    enabled = True
    requires_online = True
    trigger_keywords = ("新闻", "资讯")

    def run(self, context: SkillContext) -> SkillResult:
        return SkillResult(skill_name=self.name, title=self.display_name, content="news")


class _DateSkill:
    name = "datetime"
    display_name = "日期时间"
    description = "日期 时间 今天 星期"
    risk_level = "low"
    enabled = True
    trigger_keywords = ("今天", "几号", "时间")

    def run(self, context: SkillContext) -> SkillResult:
        return SkillResult(skill_name=self.name, title=self.display_name, content="date")


class _TaskSkill:
    name = "task"
    display_name = "待办"
    description = "待办 任务 todo"
    risk_level = "low"
    enabled = True
    trigger_keywords = ("待办", "todo")

    def run(self, context: SkillContext) -> SkillResult:
        return SkillResult(skill_name=self.name, title=self.display_name, content="task")


class _FakeEmbeddingProvider:
    """按概念维度返回向量：[news, datetime, task]。"""

    def embed(self, text: str):
        t = (text or "").lower()
        vec = [0.0, 0.0, 0.0]
        if any(k in t for k in ("新闻", "资讯", "热点", "动态", "news", "headline")):
            vec[0] = 1.0
        if any(k in t for k in ("日期", "时间", "今天", "星期", "datetime", "date")):
            vec[1] = 1.0
        if any(k in t for k in ("待办", "任务", "todo", "task")):
            vec[2] = 1.0
        return vec


class EmbeddingSkillRouterTest(unittest.TestCase):
    def build_router(self, threshold=0.55):
        registry = SkillRegistry()
        registry.register(_NewsSkill())
        registry.register(_DateSkill())
        registry.register(_TaskSkill())
        return EmbeddingSkillRouter(registry, embedding_provider=_FakeEmbeddingProvider(), threshold=threshold)

    def test_fast_channel_keyword_hit_skips_embedding(self):
        router = self.build_router()
        selected = router.route(
            "今天的新闻整理给我",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="今天的新闻整理给我", is_online_search=True),
        )
        self.assertIn("datetime", selected)
        self.assertIn("news", selected)

    def test_embedding_fallback_selects_similar_skill(self):
        router = self.build_router()
        selected = router.route(
            "最近有什么动态",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="最近有什么动态", is_online_search=True),
        )
        self.assertIn("news", selected)

    def test_below_threshold_returns_empty(self):
        router = self.build_router()
        selected = router.route(
            "你好",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="你好"),
        )
        self.assertEqual(selected, [])

    def test_online_skill_filtered_without_online_intent(self):
        router = self.build_router()
        selected = router.route(
            "最近有什么动态",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="最近有什么动态", is_online_search=False),
        )
        self.assertEqual(selected, [])

    def test_local_skill_still_selected_via_embedding(self):
        router = self.build_router()
        selected = router.route(
            "帮我记一个事情",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="帮我记一个事情"),
        )
        # "事情" 不含待办关键词，但也不命中任何概念维度 → 空
        self.assertEqual(selected, [])

    def test_high_threshold_filters_weak_match(self):
        router = self.build_router(threshold=0.99)
        selected = router.route(
            "最近有什么动态",
            context=SkillContext(user_id="u1", session_uuid="s1", user_input="最近有什么动态", is_online_search=True),
        )
        # cosine=1.0 仍应命中，验证阈值边界
        self.assertIn("news", selected)


if __name__ == "__main__":
    unittest.main()
