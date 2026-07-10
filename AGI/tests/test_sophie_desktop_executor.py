import subprocess
import tempfile
import unittest
from pathlib import Path

from Sophie.desktop.contracts import DesktopAction, DesktopActionType
from Sophie.desktop.executor import MacOSDesktopExecutor
from Sophie.desktop.policy import DesktopPermissionPolicy


class MacOSDesktopExecutorTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.home = Path(self.temp_dir.name).resolve()
        for name in ("Desktop", "Documents", "Downloads"):
            (self.home / name).mkdir()
        self.calls = []
        self.executor = MacOSDesktopExecutor(
            policy=DesktopPermissionPolicy(home=self.home),
            runner=lambda argv: self.calls.append(argv),
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_open_app_uses_fixed_bundle_identifier_arguments(self):
        result = self.executor.execute(
            DesktopAction(DesktopActionType.OPEN_APP, "com.tencent.xinWeChat")
        )

        self.assertTrue(result.success)
        self.assertEqual(self.calls, [["open", "-b", "com.tencent.xinWeChat"]])

    def test_open_browser_uses_default_url_handler(self):
        result = self.executor.execute(DesktopAction(DesktopActionType.OPEN_BROWSER))

        self.assertTrue(result.success)
        self.assertEqual(self.calls, [["open", "https://www.google.com"]])

    def test_open_path_passes_canonical_path_as_one_argument(self):
        target = self.home / "Documents" / "notes;rm.txt"
        target.write_text("hello", encoding="utf-8")

        result = self.executor.execute(DesktopAction(DesktopActionType.OPEN_PATH, str(target)))

        self.assertTrue(result.success)
        self.assertEqual(self.calls, [["open", str(target.resolve())]])

    def test_create_directory_uses_filesystem_api_and_is_idempotent(self):
        target = self.home / "Desktop" / "Sophie 测试"
        action = DesktopAction(DesktopActionType.CREATE_DIRECTORY, str(target))

        first = self.executor.execute(action)
        second = self.executor.execute(action)

        self.assertTrue(first.success)
        self.assertTrue(second.success)
        self.assertTrue(target.is_dir())
        self.assertEqual(self.calls, [])

    def test_runner_failure_returns_sanitized_failed_result(self):
        def fail(_argv):
            raise subprocess.CalledProcessError(1, ["open"], stderr="private detail")

        executor = MacOSDesktopExecutor(
            policy=DesktopPermissionPolicy(home=self.home),
            runner=fail,
        )

        result = executor.execute(
            DesktopAction(DesktopActionType.OPEN_APP, "com.tencent.xinWeChat")
        )

        self.assertFalse(result.success)
        self.assertEqual(result.error, "macOS 操作执行失败")
        self.assertNotIn("private detail", result.message)


if __name__ == "__main__":
    unittest.main()
