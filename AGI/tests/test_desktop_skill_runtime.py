from AGI.registry.runtime import build_code_default_snapshot
from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.registry.validation import validate_draft
from AGI.services.desktop_skill_runtime import match_desktop_skill


def test_published_browser_skill_extracts_query_and_builds_direct_cua_command():
    match = match_desktop_skill("用浏览器搜索开源桌面助手", build_code_default_snapshot())

    assert match is not None
    assert match.component_id == "desktop-browser-search"
    assert match.arguments == {"query": "开源桌面助手"}
    assert match.direct_command is not None
    assert match.direct_command.bundle_id == "com.google.Chrome"
    assert match.direct_command.urls == (
        "https://www.google.com/search?q=%E5%BC%80%E6%BA%90%E6%A1%8C%E9%9D%A2%E5%8A%A9%E6%89%8B",
    )


def test_published_browser_skill_accepts_natural_spoken_search_phrase():
    match = match_desktop_skill(
        "帮我打开浏览器搜索今天上海天气",
        build_code_default_snapshot(),
    )

    assert match is not None
    assert match.implementation_ref == "desktop_browser_search"
    assert match.arguments == {"query": "今天上海天气"}
    assert match.direct_command is not None


def test_wechat_skill_renders_only_the_published_bounded_procedure():
    match = match_desktop_skill("打开微信跟文件传输助手聊天", build_code_default_snapshot())

    assert match is not None
    assert match.implementation_ref == "desktop_wechat_chat"
    assert match.arguments == {"contact": "文件传输助手"}
    assert "文件传输助手" in match.instructions
    assert match.direct_command is not None
    assert match.direct_command.action == "wechat_open_chat"
    assert match.direct_command.contact == "文件传输助手"


def test_wechat_send_phrase_builds_direct_cli_command():
    match = match_desktop_skill(
        "打开微信给猪头发送一句你好",
        build_code_default_snapshot(),
    )

    assert match is not None
    assert match.direct_command is not None
    assert match.direct_command.action == "wechat_send_message"
    assert match.direct_command.contact == "猪头"
    assert match.direct_command.message == "你好"


def test_user_desktop_skill_is_preferred_over_system_trigger():
    current = build_code_default_snapshot()
    user_skill = RegistryComponentDraft(
        component_id="my-browser-search",
        component_type="skill",
        origin="user",
        name="我的浏览器搜索",
        config={
            "kind": "desktop_automation",
            "implementation_ref": "desktop_browser_search",
            "triggers": ["帮我查{query}"],
            "procedure": ["搜索 {query}"],
            "confirmation_policy": "sensitive_only",
            "enabled": True,
            "steps": [],
        },
    )
    snapshot = RegistrySnapshot(
        snapshot_id="with-user-skill",
        components=(*current.components, user_skill),
    )

    match = match_desktop_skill("帮我查量子计算", snapshot)

    assert match is not None
    assert match.component_id == "my-browser-search"


def test_desktop_skill_validation_rejects_arbitrary_implementation_and_placeholders():
    unsupported = RegistryComponentDraft(
        component_id="unsafe-desktop",
        component_type="skill",
        origin="user",
        name="任意脚本",
        config={
            "kind": "desktop_automation",
            "implementation_ref": "shell_script",
            "triggers": ["执行{script}"],
            "procedure": ["运行 {script}"],
        },
    )
    bad_placeholder = unsupported.model_copy(
        update={
            "component_id": "bad-placeholder",
            "config": {
                "kind": "desktop_automation",
                "implementation_ref": "desktop_browser_search",
                "triggers": ["搜索{password}"],
                "procedure": ["搜索"],
            },
        }
    )

    assert validate_draft(unsupported, {})[0].code == "unsupported_desktop_skill"
    assert validate_draft(bad_placeholder, {})[0].code == "invalid_desktop_skill_placeholder"
