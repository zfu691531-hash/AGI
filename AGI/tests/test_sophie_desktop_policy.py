import tempfile
import unittest
from pathlib import Path

from Sophie.desktop.contracts import DesktopAction, DesktopActionType
from Sophie.desktop.policy import DesktopPermissionPolicy


class DesktopPermissionPolicyTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.home = Path(self.temp_dir.name)
        for name in ("Desktop", "Documents", "Downloads"):
            (self.home / name).mkdir()
        self.policy = DesktopPermissionPolicy(home=self.home)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_allows_wechat_bundle_identifier(self):
        action = DesktopAction(DesktopActionType.OPEN_APP, "com.tencent.xinWeChat")

        self.assertEqual(self.policy.validate(action), action)

    def test_rejects_unlisted_application(self):
        action = DesktopAction(DesktopActionType.OPEN_APP, "com.example.unknown")

        with self.assertRaises(PermissionError):
            self.policy.validate(action)

    def test_allows_opening_existing_path_under_home(self):
        target = self.home / "Documents" / "notes.txt"
        target.write_text("hello", encoding="utf-8")
        action = DesktopAction(DesktopActionType.OPEN_PATH, str(target))

        validated = self.policy.validate(action)

        self.assertEqual(validated.target, str(target.resolve()))

    def test_rejects_opening_missing_path(self):
        action = DesktopAction(DesktopActionType.OPEN_PATH, str(self.home / "missing.txt"))

        with self.assertRaises(ValueError):
            self.policy.validate(action)

    def test_allows_creating_directory_under_desktop(self):
        target = self.home / "Desktop" / "Sophie 测试"
        action = DesktopAction(DesktopActionType.CREATE_DIRECTORY, str(target))

        validated = self.policy.validate(action)

        self.assertEqual(validated.target, str(target.resolve()))

    def test_rejects_create_directory_outside_home(self):
        outside = self.home.parent / "sophie-outside"
        action = DesktopAction(DesktopActionType.CREATE_DIRECTORY, str(outside))

        with self.assertRaises(PermissionError):
            self.policy.validate(action)

    def test_rejects_hidden_directory_creation(self):
        action = DesktopAction(
            DesktopActionType.CREATE_DIRECTORY,
            str(self.home / "Desktop" / ".hidden"),
        )

        with self.assertRaises(PermissionError):
            self.policy.validate(action)


if __name__ == "__main__":
    unittest.main()
