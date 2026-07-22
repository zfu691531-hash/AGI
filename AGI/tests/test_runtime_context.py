from datetime import datetime
import unittest
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from AGI.services.memory_service import AGIMemoryService


class RuntimeContextPromptTest(unittest.TestCase):
    def test_current_persisted_user_message_is_not_duplicated(self):
        class FakeRedis:
            def get_recent_messages(self, _user_id, _session_uuid):
                return [
                    {"role": "user", "content": "上一条", "message_uuid": "previous"},
                    {"role": "user", "content": "当前问题", "message_uuid": "current"},
                ]

        service = AGIMemoryService(redis_store=FakeRedis(), enable_long_memory=False)
        messages, _ = service.build_messages(
            user_id="u1",
            session=SimpleNamespace(session_uuid="s1", summary=""),
            current_input="当前问题",
            include_long_memory=False,
            current_message_uuid="current",
        )

        rendered = [message["content"] for message in messages]
        self.assertEqual(rendered.count("当前问题"), 1)
        self.assertEqual(rendered.count("上一条"), 1)

    def test_realtime_messages_exclude_prior_assistant_claims(self):
        class FakeRedis:
            def get_recent_messages(self, _user_id, _session_uuid):
                return [
                    {"role": "user", "content": "最近 AI 有什么更新"},
                    {"role": "assistant", "content": "未经来源验证的旧回答"},
                ]

        service = AGIMemoryService(redis_store=FakeRedis(), enable_long_memory=False)

        messages, _ = service.build_messages(
            user_id="u1",
            session=SimpleNamespace(session_uuid="s1", summary=""),
            current_input="最近 AI 圈新闻",
            is_online_search=True,
            include_long_memory=False,
        )

        rendered = str(messages)
        self.assertIn("最近 AI 有什么更新", rendered)
        self.assertNotIn("未经来源验证的旧回答", rendered)
    def test_system_prompt_includes_runtime_date_and_online_boundaries(self):
        content = AGIMemoryService._build_system_content(
            summary="",
            recalled=[],
            runtime_context={
                "now": datetime(2026, 7, 5, 21, 8, tzinfo=ZoneInfo("Asia/Shanghai")),
                "timezone": "Asia/Shanghai",
                "is_online_search": True,
            },
        )

        self.assertIn("当前日期：2026-07-05", content)
        self.assertIn("星期日", content)
        self.assertIn("Asia/Shanghai", content)
        self.assertIn("实时搜索路线：已启用", content)
        self.assertIn("天气查询需要用户提供城市或地区", content)

    def test_normal_chat_prompt_does_not_claim_network_is_disabled(self):
        content = AGIMemoryService._build_system_content(
            summary="",
            recalled=[],
            runtime_context={
                "now": datetime(2026, 7, 5, 21, 8, tzinfo=ZoneInfo("Asia/Shanghai")),
                "timezone": "Asia/Shanghai",
                "is_online_search": False,
            },
        )

        self.assertNotIn("联网：未开启", content)
        self.assertIn("普通对话路线", content)
        self.assertIn("不要推断系统存在手工联网开关", content)
        self.assertIn("汇率、股价、赛程、价格、政策法规、软件版本", content)


if __name__ == "__main__":
    unittest.main()
