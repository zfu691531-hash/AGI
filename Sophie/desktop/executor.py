import subprocess
import time
from pathlib import Path
from typing import Callable, Sequence

from Sophie.desktop.contracts import DesktopAction, DesktopActionType, ExecutionResult
from Sophie.desktop.policy import DesktopPermissionPolicy


Runner = Callable[[Sequence[str]], object]


class MacOSDesktopExecutor:
    DEFAULT_BROWSER_URL = "https://www.google.com"

    def __init__(
        self,
        policy: DesktopPermissionPolicy | None = None,
        runner: Runner | None = None,
    ):
        self.policy = policy or DesktopPermissionPolicy()
        self.runner = runner or self._run_process

    def execute(self, action: DesktopAction) -> ExecutionResult:
        started = time.monotonic()
        validated = self.policy.validate(action)
        try:
            message = self._execute_validated(validated)
        except (OSError, subprocess.SubprocessError):
            return ExecutionResult(
                success=False,
                action=validated,
                message="Sophie 暂时无法完成这个 macOS 操作。",
                duration_ms=self._duration_ms(started),
                error="macOS 操作执行失败",
            )
        return ExecutionResult(
            success=True,
            action=validated,
            message=message,
            duration_ms=self._duration_ms(started),
        )

    def _execute_validated(self, action: DesktopAction) -> str:
        if action.action_type is DesktopActionType.OPEN_APP:
            self.runner(["open", "-b", action.target])
            return "已经为你打开应用。"
        if action.action_type is DesktopActionType.OPEN_BROWSER:
            self.runner(["open", self.DEFAULT_BROWSER_URL])
            return "已经为你打开浏览器。"
        if action.action_type is DesktopActionType.OPEN_PATH:
            self.runner(["open", action.target])
            return "已经为你打开文件或目录。"
        if action.action_type is DesktopActionType.CREATE_DIRECTORY:
            target = Path(action.target)
            existed = target.is_dir()
            target.mkdir(exist_ok=True)
            return "这个文件夹已经存在。" if existed else f"已经创建文件夹：{target.name}。"
        raise PermissionError("Sophie 不支持这个桌面动作")

    @staticmethod
    def _run_process(argv: Sequence[str]) -> subprocess.CompletedProcess:
        return subprocess.run(
            list(argv),
            check=True,
            capture_output=True,
            text=True,
        )

    @staticmethod
    def _duration_ms(started: float) -> int:
        return int((time.monotonic() - started) * 1000)
