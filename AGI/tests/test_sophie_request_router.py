import tempfile
import unittest
from pathlib import Path

from Sophie.desktop.contracts import DesktopActionType, RequestKind
from Sophie.desktop.router import SophieRequestRouter


class SophieRequestRouterTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.home = Path(self.temp_dir.name)
        for name in ("Desktop", "Documents", "Downloads"):
            (self.home / name).mkdir()
        self.router = SophieRequestRouter(home=self.home)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_routes_open_wechat_as_desktop_action(self):
        decision = self.router.route("打开微信")

        self.assertEqual(decision.kind, RequestKind.DESKTOP_ACTION)
        self.assertEqual(decision.action.action_type, DesktopActionType.OPEN_APP)
        self.assertEqual(decision.action.target, "com.tencent.xinWeChat")

    def test_routes_open_browser_as_desktop_action(self):
        decision = self.router.route("帮我打开浏览器")

        self.assertEqual(decision.kind, RequestKind.DESKTOP_ACTION)
        self.assertEqual(decision.action.action_type, DesktopActionType.OPEN_BROWSER)

    def test_routes_known_downloads_directory(self):
        decision = self.router.route("打开下载目录")

        self.assertEqual(decision.action.action_type, DesktopActionType.OPEN_PATH)
        self.assertEqual(decision.action.target, str((self.home / "Downloads").resolve()))

    def test_routes_create_directory_on_desktop(self):
        decision = self.router.route("在桌面创建一个叫工作资料的文件夹")

        self.assertEqual(decision.action.action_type, DesktopActionType.CREATE_DIRECTORY)
        self.assertEqual(decision.action.target, str((self.home / "Desktop" / "工作资料").resolve()))

    def test_routes_weather_and_extracts_location(self):
        decision = self.router.route("今天上海天气怎么样")

        self.assertEqual(decision.kind, RequestKind.WEATHER)
        self.assertEqual(decision.location, "上海")
        self.assertTrue(decision.requires_online)

    def test_routes_weather_without_location(self):
        decision = self.router.route("今天天气怎么样")

        self.assertEqual(decision.kind, RequestKind.WEATHER)
        self.assertIsNone(decision.location)

    def test_extracts_location_without_query_or_date_words(self):
        decision = self.router.route("查询上海今天的天气")

        self.assertEqual(decision.location, "上海")

    def test_routes_news_as_online_request(self):
        decision = self.router.route("今天有什么重要新闻")

        self.assertEqual(decision.kind, RequestKind.NEWS)
        self.assertTrue(decision.requires_online)

    def test_routes_unmatched_text_to_general_chat(self):
        decision = self.router.route("陪我聊几句")

        self.assertEqual(decision.kind, RequestKind.CHAT)
        self.assertFalse(decision.requires_online)


if __name__ == "__main__":
    unittest.main()
