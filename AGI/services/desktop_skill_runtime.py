"""Published Registry Skill matching for supervised desktop control."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote_plus

from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.services.desktop_fast_path import FastDesktopCommand
from Sophie.security.local_gate import LocalSafetyGate


DESKTOP_SKILL_IMPLEMENTATIONS = {
    "desktop_guided": {
        "label": "通用已学习流程",
        "placeholders": frozenset(),
    },
    "desktop_browser_search": {
        "label": "浏览器搜索",
        "placeholders": frozenset({"query"}),
    },
    "desktop_wechat_chat": {
        "label": "微信联系人聊天",
        "placeholders": frozenset({"contact", "message"}),
    },
    "desktop_netease_play": {
        "label": "网易云搜索并播放",
        "placeholders": frozenset({"song", "artist"}),
    },
    "desktop_photos": {
        "label": "打开照片",
        "placeholders": frozenset({"query"}),
    },
    "desktop_finder": {
        "label": "打开访达",
        "placeholders": frozenset({"location"}),
    },
}

_PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")
_TRAILING_PUNCTUATION = re.compile(r"[\s，。！？!?、,；;：:]+$")


@dataclass(frozen=True)
class DesktopSkillMatch:
    component_id: str
    name: str
    implementation_ref: str
    arguments: dict[str, str]
    instructions: str
    direct_command: FastDesktopCommand | None = None


def match_desktop_skill(
    message: str,
    snapshot: RegistrySnapshot,
    *,
    safety_gate: LocalSafetyGate | None = None,
) -> DesktopSkillMatch | None:
    """Match a published desktop Skill without invoking a model.

    User-owned versions are checked first. A template match extracts only the
    named parameters declared by the fixed implementation contract.
    """

    normalized = _TRAILING_PUNCTUATION.sub("", message.strip())
    if not normalized:
        return None
    skills = sorted(
        (
            item
            for item in snapshot.components
            if item.component_type == "skill"
            and item.config.get("kind") == "desktop_automation"
            and item.config.get("enabled", True) is not False
        ),
        key=lambda item: item.origin != "user",
    )
    for skill in skills:
        implementation = str(skill.config.get("implementation_ref") or "")
        spec = DESKTOP_SKILL_IMPLEMENTATIONS.get(implementation)
        if spec is None:
            continue
        for template in skill.config.get("triggers", ()):
            arguments = _match_template(str(template), normalized, spec["placeholders"])
            if arguments is None:
                continue
            instructions = _render_instructions(skill, arguments)
            direct_command = _direct_command(implementation, arguments)
            if direct_command is not None:
                inspection = (safety_gate or LocalSafetyGate()).inspect(normalized)
                if inspection.sensitive_fields:
                    direct_command = None
            return DesktopSkillMatch(
                component_id=skill.component_id,
                name=skill.name,
                implementation_ref=implementation,
                arguments=arguments,
                instructions=instructions,
                direct_command=direct_command,
            )
    return None


def _match_template(
    template: str,
    message: str,
    allowed_placeholders: frozenset[str],
) -> dict[str, str] | None:
    names = _PLACEHOLDER.findall(template)
    if any(name not in allowed_placeholders for name in names) or len(names) != len(set(names)):
        return None
    if not names:
        return {} if template.casefold() == message.casefold() else None
    parts: list[str] = []
    cursor = 0
    for match in _PLACEHOLDER.finditer(template):
        parts.append(re.escape(template[cursor : match.start()]))
        name = match.group(1)
        parts.append(fr"(?P<{name}>.+?)")
        cursor = match.end()
    parts.append(re.escape(template[cursor:]))
    matched = re.fullmatch("".join(parts), message, flags=re.IGNORECASE)
    if matched is None:
        return None
    values = {name: value.strip() for name, value in matched.groupdict().items()}
    if any(not value or len(value) > 500 for value in values.values()):
        return None
    return values


def _render_instructions(skill: RegistryComponentDraft, arguments: dict[str, str]) -> str:
    procedure = skill.config.get("procedure", ())
    rendered_steps = []
    for step in procedure if isinstance(procedure, list) else ():
        text = str(step)
        for key, value in arguments.items():
            text = text.replace(f"{{{key}}}", value)
        text = _PLACEHOLDER.sub("（未提供）", text)
        rendered_steps.append(text)
    lines = "\n".join(f"{index}. {step}" for index, step in enumerate(rendered_steps, 1))
    backend_preference = skill.config.get("backend_preference", ())
    backends = (
        " → ".join(str(item) for item in backend_preference)
        if isinstance(backend_preference, list)
        else ""
    )
    return (
        f"Use the published Sophie desktop Skill '{skill.name}' ({skill.component_id}).\n"
        f"Extracted arguments: {arguments}.\n"
        "Follow this bounded procedure and do not add unrelated actions:\n"
        f"{lines}\n"
        f"Preferred backend order: {backends or 'native connector → MCP → CLI/URL scheme → accessibility → vision'}.\n"
        "Use direct computer actions when possible. Do not take a vision screenshot "
        "unless the target control or resulting state cannot be determined otherwise."
    )


def _direct_command(
    implementation: str,
    arguments: dict[str, str],
) -> FastDesktopCommand | None:
    if implementation == "desktop_browser_search" and (query := arguments.get("query")):
        url = f"https://www.google.com/search?q={quote_plus(query)}"
        return FastDesktopCommand(
            "open_app",
            "Google Chrome",
            "com.google.Chrome",
            urls=(url,),
        )
    if implementation == "desktop_wechat_chat" and (contact := arguments.get("contact")):
        message = arguments.get("message")
        return FastDesktopCommand(
            "wechat_send_message" if message else "wechat_open_chat",
            "微信",
            "com.tencent.xinWeChat",
            contact=contact,
            message=message,
        )
    if implementation == "desktop_photos" and not arguments.get("query"):
        return FastDesktopCommand("open_app", "照片", "com.apple.Photos")
    if implementation == "desktop_finder" and not arguments.get("location"):
        return FastDesktopCommand("open_app", "访达", "com.apple.finder")
    return None
