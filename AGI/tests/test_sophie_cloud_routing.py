import unittest

from Sophie.desktop.contracts import ProcessingRoute, RequestKind
from Sophie.desktop.router import SophieRequestRouter


class SophieCloudRoutingTest(unittest.TestCase):
    def setUp(self):
        self.router = SophieRequestRouter()

    def test_natural_chat_goes_directly_to_cloud_fast(self):
        decision = self.router.route("你是谁？")

        self.assertEqual(decision.kind, RequestKind.CHAT)
        self.assertEqual(decision.route, ProcessingRoute.CLOUD_FAST)
        self.assertFalse(decision.profile.requires_realtime)

    def test_rewrite_goes_directly_to_cloud_fast(self):
        decision = self.router.route("帮我把这句话改得礼貌一些")

        self.assertEqual(decision.route, ProcessingRoute.CLOUD_FAST)

    def test_long_complex_analysis_upgrades_to_cloud_reasoning(self):
        decision = self.router.route("请深入分析这份长文并给出严谨推理")

        self.assertEqual(decision.route, ProcessingRoute.CLOUD_REASONING)
        self.assertTrue(decision.profile.requires_reasoning)

    def test_general_current_events_use_cloud_search(self):
        decision = self.router.route("今天有什么值得关注的事情？")

        self.assertEqual(decision.kind, RequestKind.REALTIME_SEARCH)
        self.assertEqual(decision.route, ProcessingRoute.CLOUD_SEARCH)
        self.assertTrue(decision.profile.requires_realtime)

    def test_users_exact_recent_ai_update_question_uses_search(self):
        decision = self.router.route("最近的ai有咩用什么更新")

        self.assertEqual(decision.kind, RequestKind.REALTIME_SEARCH)
        self.assertEqual(decision.route, ProcessingRoute.CLOUD_SEARCH)

    def test_volatile_recent_questions_use_search(self):
        examples = (
            "最近 AI 有哪些更新？",
            "现在美元汇率是多少？",
            "目前 iPhone 最新价格是多少？",
            "今年这项政策有什么变化？",
            "刚刚的比赛结果怎么样？",
            "这个软件新版本更新了什么？",
        )

        for text in examples:
            with self.subTest(text=text):
                self.assertEqual(self.router.route(text).route, ProcessingRoute.CLOUD_SEARCH)

    def test_stable_knowledge_question_does_not_force_search(self):
        self.assertEqual(self.router.route("爱因斯坦是谁？").route, ProcessingRoute.CLOUD_FAST)

    def test_inherently_changing_external_facts_use_search_without_latest_word(self):
        examples = (
            "OpenAI 的 CEO 是谁？",
            "人民币兑美元汇率多少？",
            "苹果公司股价是多少？",
            "湖人下一场比赛几点？",
            "东京迪士尼营业时间是什么？",
            "去日本需要签证吗？",
            "React 稳定版本是多少？",
            "这款手机多少钱？",
            "MU5103 航班是否延误？",
            "上海地铁运营到几点？",
        )

        for text in examples:
            with self.subTest(text=text):
                self.assertEqual(self.router.route(text).route, ProcessingRoute.CLOUD_SEARCH)

    def test_connectivity_status_question_is_local_system_status(self):
        decision = self.router.route("联网功能为什么没开启")

        self.assertEqual(decision.kind, RequestKind.SYSTEM_STATUS)
        self.assertEqual(decision.route, ProcessingRoute.LOCAL_TOOL)

    def test_desktop_action_stays_local(self):
        decision = self.router.route("打开微信")

        self.assertEqual(decision.route, ProcessingRoute.LOCAL_TOOL)

    def test_weather_without_city_requests_browser_location(self):
        decision = self.router.route("今天天气怎么样？")

        self.assertEqual(decision.route, ProcessingRoute.WEATHER_TOOL)
        self.assertTrue(decision.needs_location)

    def test_real_identity_number_is_redacted_before_cloud(self):
        identity_number = "11010519491231002X"
        decision = self.router.route(f"我的身份证号是{identity_number}，过期后怎么办？")

        self.assertEqual(decision.route, ProcessingRoute.CLOUD_FAST)
        self.assertNotIn(identity_number, decision.safe_text)
        self.assertIn("[身份证号_1]", decision.safe_text)
        self.assertIn("identity_number", decision.profile.sensitive_fields)

    def test_identity_topic_without_number_is_normal_cloud_question(self):
        decision = self.router.route("身份证过期怎么办？")

        self.assertEqual(decision.route, ProcessingRoute.CLOUD_FAST)
        self.assertEqual(decision.safe_text, "身份证过期怎么办？")
        self.assertEqual(decision.profile.sensitive_fields, ())

    def test_authentication_values_are_locally_redacted_then_route_to_cloud(self):
        secret = "very-secret-token-123"
        decision = self.router.route(f"帮我继续配置，Authorization: Bearer {secret}")

        self.assertEqual(decision.route, ProcessingRoute.CLOUD_FAST)
        self.assertNotIn(secret, decision.safe_text)
        self.assertIn("[Token_1]", decision.safe_text)
        self.assertIn("token", decision.profile.sensitive_fields)


if __name__ == "__main__":
    unittest.main()
