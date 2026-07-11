import unittest
from unittest.mock import patch

from AGI.models.schemas import ChatRequest
from AGI.services.chat_service import AGIChatService
from Sophie.desktop.router import SophieRequestRouter


class ChatProviderSelectionTest(unittest.TestCase):
    def test_chat_request_accepts_provider_and_voice_fields(self):
        request = ChatRequest(
            message="你好",
            provider_name="local",
            model_name="qwen2.5:7b",
            enable_voice_reply=True,
            voice="zh_female",
        )

        self.assertEqual(request.provider_name, "local")
        self.assertTrue(request.enable_voice_reply)
        self.assertEqual(request.voice, "zh_female")

    def test_normal_chat_selects_cloud_fast_before_local_fallback(self):
        service = AGIChatService.__new__(AGIChatService)
        decision = SophieRequestRouter().route("你是谁？")

        with patch("AGI.services.chat_service.create_chat_provider", side_effect=lambda name, model=None: (name, model)):
            primary, fallback = service._providers_for_decision(decision)

        self.assertEqual(primary[0], "deepseek")
        self.assertEqual(fallback, ("local", "qwen3:8b"))

    def test_realtime_search_selects_qwen_without_local_fallback(self):
        service = AGIChatService.__new__(AGIChatService)
        decision = SophieRequestRouter().route("今天有什么值得关注的事情？")

        with patch("AGI.services.chat_service.create_chat_provider", side_effect=lambda name, model=None: (name, model)):
            primary, fallback = service._providers_for_decision(decision)

        self.assertEqual(primary[0], "qwen")
        self.assertIsNone(fallback)

    def test_realtime_search_instructions_require_clickable_sources(self):
        service = AGIChatService.__new__(AGIChatService)
        decision = SophieRequestRouter().route("今天有什么值得关注的事情？")
        messages = [{"role": "user", "content": decision.safe_text}]

        prepared = service._prepare_cloud_messages(messages, decision)

        self.assertIn("完整 URL", prepared[0]["content"])
        self.assertIn("无法提供", prepared[0]["content"])

    def test_news_search_instructions_forbid_claims_outside_verified_feed(self):
        service = AGIChatService.__new__(AGIChatService)
        decision = SophieRequestRouter().route("最近 AI 圈的新闻")

        prepared = service._prepare_cloud_messages(
            [{"role": "user", "content": decision.safe_text}],
            decision,
        )

        self.assertIn("带发布时间的新闻检索条目", prepared[0]["content"])
        self.assertIn("不得补充", prepared[0]["content"])

    def test_cloud_messages_never_contain_original_identity_number(self):
        service = AGIChatService.__new__(AGIChatService)
        identity_number = "11010519491231002X"
        decision = SophieRequestRouter().route(f"身份证号是{identity_number}，过期怎么办？")

        prepared = service._prepare_cloud_messages(
            [{"role": "user", "content": decision.safe_text}],
            decision,
        )

        self.assertNotIn(identity_number, str(prepared))
        self.assertIn("[身份证号_1]", str(prepared))

    def test_recent_news_uses_timestamped_tool_sources_not_model_links(self):
        skill_sources = [
            {
                "title": "Verified fresh AI news",
                "url": "https://news.example/fresh",
                "source_type": "news",
                "published_at": "Fri, 10 Jul 2026 08:00:00 GMT",
            }
        ]

        sources = AGIChatService._resolve_search_sources(
            "模型声称来源 https://invented.example/story",
            "最近 AI 圈的新闻",
            skill_sources,
        )

        self.assertEqual(sources, skill_sources)

    def test_recent_news_fails_without_timestamped_tool_sources(self):
        with self.assertRaisesRegex(RuntimeError, "fresh news sources"):
            AGIChatService._resolve_search_sources(
                "模型声称来源 https://invented.example/story",
                "最近 AI 圈的新闻",
                [],
            )


if __name__ == "__main__":
    unittest.main()
