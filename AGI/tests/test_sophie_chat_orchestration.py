import unittest

from AGI.skills.core.base import SkillResult, SkillSource
from Sophie.desktop.contracts import ExecutionResult, RequestKind
from Sophie.services.request_orchestrator import SophieRequestOrchestrator


class FakeExecutor:
    def __init__(self):
        self.actions = []

    def execute(self, action):
        self.actions.append(action)
        return ExecutionResult(True, action, "已经为你打开微信。", duration_ms=3)


class FakeWeatherSkill:
    def __init__(self):
        self.coordinates = []

    def run(self, context):
        return SkillResult(
            skill_name="weather",
            title="天气查询",
            content="中国 上海当前多云，气温 26°C。",
            sources=[
                SkillSource(
                    title="上海实时天气 - Open-Meteo",
                    url="https://open-meteo.com/",
                    source_type="weather",
                )
            ],
        )

    def run_coordinates(self, context, latitude, longitude):
        self.coordinates.append((latitude, longitude))
        return self.run(context)


class FakeNewsSkill:
    def __init__(self, success=True):
        self.success = success

    def run(self, context):
        return SkillResult(
            skill_name="news_research",
            title="新闻检索",
            content="新闻来源不可用" if not self.success else "1. 已验证新闻",
            success=self.success,
            sources=[] if not self.success else [
                SkillSource(title="已验证新闻", url="https://example.com/news", source_type="news")
            ],
            error_msg=None if self.success else "feed unavailable",
        )


class SophieChatOrchestrationTest(unittest.TestCase):
    def test_desktop_action_returns_direct_response_without_llm(self):
        executor = FakeExecutor()
        orchestrator = SophieRequestOrchestrator(executor=executor, weather_skill=FakeWeatherSkill())

        response = orchestrator.handle("打开微信", user_id="u1", session_uuid="s1")

        self.assertEqual(response.answer, "已经为你打开微信。")
        self.assertEqual(response.desktop_action["target"], "com.tencent.xinWeChat")
        self.assertEqual(len(executor.actions), 1)

    def test_weather_returns_grounded_direct_response(self):
        orchestrator = SophieRequestOrchestrator(
            executor=FakeExecutor(), weather_skill=FakeWeatherSkill()
        )

        response = orchestrator.handle("今天上海天气怎么样", user_id="u1", session_uuid="s1")

        self.assertIn("26", response.answer)
        self.assertEqual(response.sources[0]["source_type"], "weather")

    def test_weather_coordinates_are_sent_to_professional_tool(self):
        weather = FakeWeatherSkill()
        orchestrator = SophieRequestOrchestrator(executor=FakeExecutor(), weather_skill=weather)

        response = orchestrator.handle(
            "今天天气怎么样",
            user_id="u1",
            session_uuid="s1",
            latitude=31.23,
            longitude=121.47,
        )

        self.assertIn("26", response.answer)
        self.assertEqual(weather.coordinates, [(31.23, 121.47)])

    def test_news_is_grounded_directly_without_a_second_cloud_search(self):
        orchestrator = SophieRequestOrchestrator(
            executor=FakeExecutor(), weather_skill=FakeWeatherSkill(), news_skill=FakeNewsSkill()
        )

        decision = orchestrator.route("今天有什么重要新闻")

        self.assertEqual(decision.kind, RequestKind.NEWS)
        self.assertTrue(decision.requires_online)
        response = orchestrator.handle("今天有什么重要新闻", "u1", "s1")
        self.assertTrue(response.success)
        self.assertEqual(response.sources[0]["source_type"], "news")

    def test_news_source_failure_remains_failed_and_does_not_call_a_model(self):
        orchestrator = SophieRequestOrchestrator(
            executor=FakeExecutor(), weather_skill=FakeWeatherSkill(), news_skill=FakeNewsSkill(False)
        )

        response = orchestrator.handle("今天有什么重要新闻", "u1", "s1")

        self.assertFalse(response.success)
        self.assertEqual(response.error_msg, "feed unavailable")

    def test_general_chat_is_not_direct_or_online(self):
        orchestrator = SophieRequestOrchestrator(
            executor=FakeExecutor(), weather_skill=FakeWeatherSkill()
        )

        decision = orchestrator.route("陪我聊几句")

        self.assertEqual(decision.kind, RequestKind.CHAT)
        self.assertFalse(decision.requires_online)
        self.assertIsNone(orchestrator.handle("陪我聊几句", "u1", "s1"))

    def test_connectivity_status_is_answered_from_local_system_facts(self):
        orchestrator = SophieRequestOrchestrator(
            executor=FakeExecutor(), weather_skill=FakeWeatherSkill()
        )

        response = orchestrator.handle("联网功能为什么没开启", "u1", "s1")

        self.assertIn("自动", response.answer)
        self.assertIn("实时搜索", response.answer)
        self.assertIn("不需要手动", response.answer)
        self.assertEqual(response.route, "local_tool")


if __name__ == "__main__":
    unittest.main()
