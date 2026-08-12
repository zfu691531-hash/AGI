"""Deterministic fast path for explicit, low-risk desktop commands.

The general Hermes loop remains the fallback for ambiguous, sensitive, or
multi-step requests. This adapter only handles a deliberately narrow grammar
and invokes the same cua-driver backend that Hermes uses for computer control.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Mapping


FastDesktopAction = Literal[
    "open_app",
    "focus_app",
    "wechat_open_chat",
    "wechat_send_message",
]

_TRAILING_PUNCTUATION = re.compile(r"[\s，。！？!?、,；;：:]+$")
_CHINESE_COMMAND = re.compile(
    r"^(?:请(?:帮我)?|麻烦(?:帮我)?)?(?P<verb>打开|启动|运行|唤起|切换到|转到|显示)(?:一下)?(?P<target>.+)$",
    re.IGNORECASE,
)
_ENGLISH_COMMAND = re.compile(
    r"^(?:please\s+)?(?P<verb>open|launch|start|show|switch\s+to|focus)\s+(?P<target>.+)$",
    re.IGNORECASE,
)
_SAFE_APP_NAME = re.compile(r"[\w\u3400-\u9fff .+&()（）-]{1,80}", re.UNICODE)
_COMPLEX_OR_SENSITIVE_TARGET = re.compile(
    r"(?i)(?:https?://|[/\\]|密码|口令|验证码|密钥|令牌|钥匙串|keychain|"
    r"1password|authenticator|验证器|钱包|银行|删除|清空|卸载|安装|发送|"
    r"发布|上传|支付|购买|转账|登录|注册|授权|设置权限|点击|输入|搜索|"
    r"并|然后|之后|同时|以及|再打开|再关闭)"
)

_APP_BUNDLE_IDS = {
    "calculator": "com.apple.calculator",
    "计算器": "com.apple.calculator",
    "notes": "com.apple.Notes",
    "备忘录": "com.apple.Notes",
    "calendar": "com.apple.iCal",
    "日历": "com.apple.iCal",
    "reminders": "com.apple.reminders",
    "提醒事项": "com.apple.reminders",
    "mail": "com.apple.mail",
    "邮件": "com.apple.mail",
    "messages": "com.apple.MobileSMS",
    "信息": "com.apple.MobileSMS",
    "短信": "com.apple.MobileSMS",
    "music": "com.apple.Music",
    "音乐": "com.apple.Music",
    "maps": "com.apple.Maps",
    "地图": "com.apple.Maps",
    "finder": "com.apple.finder",
    "访达": "com.apple.finder",
    "photos": "com.apple.Photos",
    "照片": "com.apple.Photos",
    "微信": "com.tencent.xinWeChat",
    "wechat": "com.tencent.xinWeChat",
    "网易云": "com.netease.163music",
    "网易云音乐": "com.netease.163music",
    "netease music": "com.netease.163music",
    "safari": "com.apple.Safari",
    "chrome": "com.google.Chrome",
    "google chrome": "com.google.Chrome",
    "系统设置": "com.apple.systempreferences",
    "system settings": "com.apple.systempreferences",
}


class DesktopFastPathError(RuntimeError):
    """The direct action was unavailable or could not be completed safely."""


@dataclass(frozen=True)
class FastDesktopCommand:
    action: FastDesktopAction
    app_name: str
    bundle_id: str | None = None
    urls: tuple[str, ...] = ()
    contact: str | None = None
    message: str | None = None


@dataclass(frozen=True)
class FastDesktopResult:
    command: FastDesktopCommand
    duration_ms: int
    app_name: str
    bundle_id: str | None
    pid: int
    focused: bool

    @property
    def speech(self) -> str:
        if self.command.action == "wechat_send_message":
            return f"已给{self.command.contact or '联系人'}发送微信消息。"
        if self.command.action == "wechat_open_chat":
            return f"已打开与{self.command.contact or '联系人'}的微信聊天。"
        verb = "已切换到" if self.command.action == "focus_app" else "已打开"
        return f"{verb}{self.app_name}。"


def parse_fast_desktop_command(message: str) -> FastDesktopCommand | None:
    """Recognize only exact one-step app open/focus requests.

    A rejected command is intentionally not an error: it falls through to the
    Hermes planner and its normal privacy/approval policy.
    """

    normalized = _TRAILING_PUNCTUATION.sub("", message.strip())
    if not normalized or len(normalized) > 120:
        return None
    match = _CHINESE_COMMAND.fullmatch(normalized) or _ENGLISH_COMMAND.fullmatch(normalized)
    if match is None:
        return None
    target = match.group("target").strip(" \t'\"“”‘’")
    if not target or _SAFE_APP_NAME.fullmatch(target) is None:
        return None
    if _COMPLEX_OR_SENSITIVE_TARGET.search(target):
        return None

    verb = re.sub(r"\s+", " ", match.group("verb").strip().lower())
    action: FastDesktopAction = (
        "focus_app" if verb in {"切换到", "转到", "显示", "show", "switch to", "focus"} else "open_app"
    )
    return FastDesktopCommand(
        action=action,
        app_name=target,
        bundle_id=_APP_BUNDLE_IDS.get(target.casefold()),
    )


class CuaDesktopFastPath:
    """Small cua-driver CLI adapter with a secret-minimized child environment."""

    def __init__(self, executable: str, *, timeout_seconds: float = 6.0) -> None:
        self.executable = executable
        self.timeout_seconds = timeout_seconds

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str] | None = None,
    ) -> "CuaDesktopFastPath":
        values = environment if environment is not None else os.environ
        configured = values.get("SOPHIE_CUA_DRIVER_PATH", "").strip()
        candidates = [configured] if configured else []
        resolved = shutil.which("cua-driver")
        if resolved:
            candidates.append(resolved)
        user_home = Path.home()
        candidates.extend(
            str(path)
            for path in (
                user_home / ".local/bin/cua-driver",
                user_home / ".cargo/bin/cua-driver",
                Path("/opt/homebrew/bin/cua-driver"),
                Path("/usr/local/bin/cua-driver"),
            )
        )
        executable = next(
            (candidate for candidate in candidates if candidate and os.access(candidate, os.X_OK)),
            None,
        )
        # LaunchServices and app-specific CLI adapters do not require the
        # generic visual driver. _call still fails closed when it is needed.
        return cls(executable or "")

    def execute(self, command: FastDesktopCommand) -> FastDesktopResult:
        started = time.monotonic()
        if command.action in {"wechat_open_chat", "wechat_send_message"}:
            return self._execute_wechat(command, started)
        if command.bundle_id and Path("/usr/bin/open").is_file():
            return self._execute_launch_services(command, started)
        launch_args = {"name": command.app_name}
        if command.bundle_id:
            launch_args = {"bundle_id": command.bundle_id}
        if command.urls:
            launch_args["urls"] = list(command.urls)
        launched = self._call("launch_app", launch_args)
        pid = launched.get("pid")
        launch_state = launched.get("launch_state")
        if not isinstance(pid, int) or (
            isinstance(launch_state, dict) and launch_state.get("process_running") is False
        ):
            raise DesktopFastPathError("app_launch_failed")

        window_id = self._first_window_id(launched)
        focus_args: dict[str, object] = {"pid": pid}
        if window_id is not None:
            focus_args["window_id"] = window_id
        focused = False
        try:
            focus_result = self._call("bring_to_front", focus_args)
            focused = self._action_succeeded(focus_result)
        except DesktopFastPathError:
            # The app was successfully launched. A focus failure must not cause
            # a duplicate Hermes launch; later interactive commands can recover.
            focused = False

        result_name = launched.get("name")
        result_bundle_id = launched.get("bundle_id")
        return FastDesktopResult(
            command=command,
            duration_ms=round((time.monotonic() - started) * 1000),
            app_name=result_name if isinstance(result_name, str) and result_name else command.app_name,
            bundle_id=result_bundle_id if isinstance(result_bundle_id, str) else command.bundle_id,
            pid=pid,
            focused=focused,
        )

    def _execute_launch_services(
        self,
        command: FastDesktopCommand,
        started: float,
    ) -> FastDesktopResult:
        argv = ["/usr/bin/open", "-b", command.bundle_id or ""]
        argv.extend(command.urls)
        try:
            completed = subprocess.run(
                argv,
                check=False,
                capture_output=True,
                text=True,
                timeout=min(self.timeout_seconds, 4.0),
                env=self._child_env(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DesktopFastPathError("launch_services_call_failed") from exc
        if completed.returncode != 0:
            raise DesktopFastPathError("launch_services_call_failed")
        return FastDesktopResult(
            command=command,
            duration_ms=round((time.monotonic() - started) * 1000),
            app_name=command.app_name,
            bundle_id=command.bundle_id,
            pid=0,
            focused=True,
        )

    def _execute_wechat(
        self,
        command: FastDesktopCommand,
        started: float,
    ) -> FastDesktopResult:
        contact = (command.contact or "").strip()
        message = (command.message or "").strip()
        if not contact or len(contact) > 160 or len(message) > 500:
            raise DesktopFastPathError("invalid_wechat_arguments")
        if command.action == "wechat_send_message" and not message:
            raise DesktopFastPathError("invalid_wechat_arguments")
        script = r'''
on run argv
    set contactName to item 1 of argv
    set messageText to item 2 of argv
    set shouldSend to item 3 of argv
    set savedClipboard to the clipboard
    try
        tell application "System Events" to tell process "WeChat"
            set frontmost to true
            key code 53
            key code 53
            keystroke "f" using command down
            delay 0.2
            set the clipboard to contactName
            keystroke "v" using command down
            delay 0.45
            key code 125
            key code 36
            delay 0.35
            if (count of windows) is not 1 then error "wechat_contact_not_selected"
            if shouldSend is "true" then
                set the clipboard to messageText
                keystroke "v" using command down
                delay 0.08
                key code 36
                delay 0.15
            end if
        end tell
        set the clipboard to savedClipboard
        return "ok"
    on error errorMessage number errorNumber
        try
            set the clipboard to savedClipboard
        end try
        error errorMessage number errorNumber
    end try
end run
'''.strip()
        try:
            completed = subprocess.run(
                [
                    "/usr/bin/osascript",
                    "-e",
                    script,
                    contact,
                    message,
                    "true" if command.action == "wechat_send_message" else "false",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=min(self.timeout_seconds, 6.0),
                env=self._child_env(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DesktopFastPathError("wechat_cli_call_failed") from exc
        if completed.returncode != 0 or completed.stdout.strip() != "ok":
            raise DesktopFastPathError("wechat_cli_action_failed")
        return FastDesktopResult(
            command=command,
            duration_ms=round((time.monotonic() - started) * 1000),
            app_name="微信",
            bundle_id="com.tencent.xinWeChat",
            pid=0,
            focused=True,
        )

    def _call(self, tool_name: str, arguments: dict[str, object]) -> dict[str, object]:
        if not self.executable:
            raise DesktopFastPathError("cua_driver_unavailable")
        child_env = self._child_env()
        try:
            completed = subprocess.run(
                [self.executable, "call", tool_name, json.dumps(arguments, ensure_ascii=False)],
                check=False,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                env=child_env,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DesktopFastPathError("cua_driver_call_failed") from exc
        if completed.returncode != 0:
            raise DesktopFastPathError("cua_driver_call_failed")
        try:
            payload = json.loads(completed.stdout)
        except (TypeError, ValueError) as exc:
            raise DesktopFastPathError("invalid_cua_driver_response") from exc
        if not isinstance(payload, dict) or payload.get("error"):
            raise DesktopFastPathError("cua_driver_action_failed")
        return payload

    @staticmethod
    def _child_env() -> dict[str, str]:
        child_env = {
            key: value
            for key in ("HOME", "PATH", "TMPDIR", "LANG", "LC_ALL", "USER", "LOGNAME")
            if (value := os.environ.get(key))
        }
        child_env["CUA_TELEMETRY_DISABLED"] = "1"
        return child_env

    @staticmethod
    def _first_window_id(payload: Mapping[str, object]) -> int | None:
        windows = payload.get("windows")
        if not isinstance(windows, list):
            return None
        for window in windows:
            if isinstance(window, dict) and isinstance(window.get("window_id"), int):
                return window["window_id"]
        return None

    @staticmethod
    def _action_succeeded(payload: Mapping[str, object]) -> bool:
        if payload.get("success") is False or payload.get("error"):
            return False
        verdict = payload.get("verdict")
        if isinstance(verdict, dict) and verdict.get("allowed") is False:
            return False
        return True
