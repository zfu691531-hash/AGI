import json
import subprocess
from unittest.mock import patch

import pytest

from AGI.services.desktop_fast_path import (
    CuaDesktopFastPath,
    DesktopFastPathError,
    FastDesktopCommand,
    parse_fast_desktop_command,
)


@pytest.mark.parametrize(
    ("utterance", "action", "app_name", "bundle_id"),
    [
        ("打开计算器", "open_app", "计算器", "com.apple.calculator"),
        ("请帮我启动一下备忘录。", "open_app", "备忘录", "com.apple.Notes"),
        ("切换到 Safari", "focus_app", "Safari", "com.apple.Safari"),
        ("please open Google Chrome", "open_app", "Google Chrome", "com.google.Chrome"),
    ],
)
def test_parser_accepts_only_explicit_one_step_app_commands(
    utterance,
    action,
    app_name,
    bundle_id,
):
    command = parse_fast_desktop_command(utterance)

    assert command is not None
    assert command.action == action
    assert command.app_name == app_name
    assert command.bundle_id == bundle_id


@pytest.mark.parametrize(
    "utterance",
    [
        "打开计算器并删除文件",
        "打开密码管理器",
        "打开银行",
        "打开 https://example.com",
        "在计算器里计算 2+2",
        "帮我处理一下桌面",
    ],
)
def test_parser_rejects_complex_sensitive_and_ambiguous_commands(utterance):
    assert parse_fast_desktop_command(utterance) is None


def test_executor_uses_cua_launch_then_focus_for_unmapped_app_without_forwarding_cloud_secrets():
    launch_payload = {
        "pid": 42,
        "bundle_id": "com.example.unknown",
        "name": "Unknown",
        "launch_state": {"process_running": True, "window_ready": True},
        "windows": [{"window_id": 99}],
    }
    focus_payload = {"success": True}
    completed = [
        subprocess.CompletedProcess([], 0, stdout=json.dumps(launch_payload), stderr=""),
        subprocess.CompletedProcess([], 0, stdout=json.dumps(focus_payload), stderr=""),
    ]
    command = FastDesktopCommand("open_app", "Unknown")

    with patch("AGI.services.desktop_fast_path.subprocess.run", side_effect=completed) as run:
        with patch.dict(
            "AGI.services.desktop_fast_path.os.environ",
            {"HOME": "/tmp/test-user", "PATH": "/usr/bin", "DASHSCOPE_API_KEY": "private"},
            clear=True,
        ):
            result = CuaDesktopFastPath("/test/cua-driver").execute(command)

    assert result.pid == 42
    assert result.focused is True
    assert result.speech == "已打开Unknown。"
    assert run.call_count == 2
    assert run.call_args_list[0].args[0][1:3] == ["call", "launch_app"]
    assert run.call_args_list[1].args[0][1:3] == ["call", "bring_to_front"]
    assert "DASHSCOPE_API_KEY" not in run.call_args_list[0].kwargs["env"]


def test_known_app_and_url_use_fast_launch_services_cli():
    command = FastDesktopCommand(
        "open_app",
        "Google Chrome",
        "com.google.Chrome",
        urls=("https://www.google.com/search?q=Sophie",),
    )
    completed = subprocess.CompletedProcess([], 0, stdout="", stderr="")

    with patch("AGI.services.desktop_fast_path.subprocess.run", return_value=completed) as run:
        result = CuaDesktopFastPath("/test/cua-driver").execute(command)

    assert result.focused is True
    assert result.pid == 0
    assert run.call_count == 1
    assert run.call_args.args[0] == [
        "/usr/bin/open",
        "-b",
        "com.google.Chrome",
        "https://www.google.com/search?q=Sophie",
    ]


def test_wechat_send_uses_static_osascript_and_restores_clipboard():
    command = FastDesktopCommand(
        "wechat_send_message",
        "微信",
        "com.tencent.xinWeChat",
        contact="猪头",
        message="你好",
    )
    completed = subprocess.CompletedProcess([], 0, stdout="ok\n", stderr="")

    with patch("AGI.services.desktop_fast_path.subprocess.run", return_value=completed) as run:
        result = CuaDesktopFastPath("").execute(command)

    assert result.speech == "已给猪头发送微信消息。"
    argv = run.call_args.args[0]
    assert argv[:2] == ["/usr/bin/osascript", "-e"]
    assert argv[-3:] == ["猪头", "你好", "true"]
    assert "set the clipboard to savedClipboard" in argv[2]
    assert "DASHSCOPE_API_KEY" not in run.call_args.kwargs["env"]


def test_executor_fails_closed_when_launch_does_not_return_a_process():
    completed = subprocess.CompletedProcess(
        [],
        0,
        stdout=json.dumps({"launch_state": {"process_running": False}}),
        stderr="",
    )
    with patch("AGI.services.desktop_fast_path.subprocess.run", return_value=completed):
        with pytest.raises(DesktopFastPathError, match="app_launch_failed"):
            CuaDesktopFastPath("/test/cua-driver").execute(
                FastDesktopCommand("open_app", "Unknown")
            )
