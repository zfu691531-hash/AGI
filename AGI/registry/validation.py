import re
from pathlib import Path
from typing import Any

from AGI.registry.prompt_composer import prompt_composer
from AGI.registry.schemas import PromptComposition, RegistryComponentDraft, RegistrySnapshot, RegistryValidationError, RequestScope

_SECRET_TOKENS = ("password", "token", "cookie", "verification", "credential", "secret", "api_key")
_SUPPORTED_ASSETS = {
    "model": {"qwen3:8b"},
    "provider": {"ollama"},
    "router": {"sophie-router"},
    "tool": {"weather", "calculator", "datetime"},
}
_CONFIRMATION_POLICIES = {"auto", "confirm_writes", "confirm_all"}
_MCP_TOOL_CATALOG = {
    "sophie-local-files": {
        "list_files", "read_text", "search_files", "file_info",
        "create_folder", "write_text",
    },
    "sophie-git-readonly": {
        "git_status", "git_log", "git_branches", "git_diff_summary",
    },
}
_DESKTOP_SKILL_PLACEHOLDERS = {
    "desktop_guided": set(),
    "desktop_browser_search": {"query"},
    "desktop_wechat_chat": {"contact", "message"},
    "desktop_netease_play": {"song", "artist"},
    "desktop_photos": {"query"},
    "desktop_finder": {"location"},
}


def _contains_secret_key(value: Any) -> bool:
    if isinstance(value, dict):
        return any(any(token in str(key).lower() for token in _SECRET_TOKENS) or _contains_secret_key(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_contains_secret_key(item) for item in value)
    return False


def validate_draft(draft: RegistryComponentDraft, published_lookup: dict[tuple[str, str], object]) -> list[RegistryValidationError]:
    if _contains_secret_key(draft.config):
        return [RegistryValidationError(code="secret_field_forbidden", message="配置不能包含凭据或密钥字段。")]
    if draft.component_type == "prompt":
        content = draft.config.get("content")
        if not isinstance(content, str):
            return [RegistryValidationError(code="invalid_prompt_content", message="Prompt 内容必须是文本。")]
        segment = draft.config.get("segment")
        if draft.origin == "user" and segment not in (None, "", "user_preference"):
            return [RegistryValidationError(code="protected_prompt_segment", message="用户 Prompt 只能作为用户偏好，不能覆盖系统阶段。")]
    selected_asset = draft.config.get("implementation_ref") if draft.component_type == "tool" else draft.config.get("asset_ref")
    if draft.component_type in _SUPPORTED_ASSETS and selected_asset not in _SUPPORTED_ASSETS[draft.component_type]:
        return [RegistryValidationError(code="unsupported_asset_ref", message="只能选择 Sophie 已支持的运行资产。")]
    if draft.component_type == "skill":
        if draft.config.get("kind") == "desktop_automation":
            implementation = draft.config.get("implementation_ref")
            allowed_placeholders = _DESKTOP_SKILL_PLACEHOLDERS.get(str(implementation))
            if allowed_placeholders is None:
                return [RegistryValidationError(code="unsupported_desktop_skill", message="只能选择 Sophie 已注册的桌面 Skill 实现。")]
            triggers = draft.config.get("triggers")
            if not isinstance(triggers, list) or not 1 <= len(triggers) <= 20:
                return [RegistryValidationError(code="invalid_desktop_skill_triggers", message="桌面 Skill 需要 1 到 20 条触发语句。")]
            for trigger in triggers:
                if not isinstance(trigger, str) or not trigger.strip() or len(trigger) > 160:
                    return [RegistryValidationError(code="invalid_desktop_skill_trigger", message="每条触发语句必须是 160 字以内的文本。")]
                placeholders = re.findall(r"\{([a-z_][a-z0-9_]*)\}", trigger)
                if len(placeholders) != len(set(placeholders)) or not set(placeholders).issubset(allowed_placeholders):
                    return [RegistryValidationError(code="invalid_desktop_skill_placeholder", message="触发语句包含不受支持或重复的参数占位符。")]
            procedure = draft.config.get("procedure")
            if not isinstance(procedure, list) or not 1 <= len(procedure) <= 20 or any(
                not isinstance(step, str) or not step.strip() or len(step) > 500 for step in procedure
            ):
                return [RegistryValidationError(code="invalid_desktop_skill_procedure", message="桌面 Skill 需要 1 到 20 条有效操作说明。")]
            if draft.config.get("confirmation_policy", "sensitive_only") not in {"auto", "sensitive_only", "confirm_all"}:
                return [RegistryValidationError(code="invalid_confirmation_policy", message="桌面 Skill 确认策略无效。")]
            return []
        steps = draft.config.get("steps", [])
        if not isinstance(steps, list):
            return [RegistryValidationError(code="invalid_skill_steps", message="Skill 步骤必须是列表。")]
        # v1 workflows are intentionally a bounded recipe, not a general
        # purpose agent/programming surface. Context retrieval is a pipeline
        # stage and never appears in the model's tool catalogue.
        stages = [step.get("stage") for step in steps]
        # Existing published recipes predate explicit ``stage``.  Keep them
        # readable/testable during migration; every new staged recipe is
        # strictly bounded by the v1 pipeline below.
        if any(stage is not None for stage in stages) and stages != ["retrieve_context", "prompt", "tool", "format_output"]:
            return [RegistryValidationError(code="unsupported_skill_pipeline", message="首期 Skill 只能按 retrieve_context → prompt → tool → format_output 顺序执行。")]
        for step in steps:
            if not isinstance(step, dict):
                return [RegistryValidationError(code="invalid_skill_step", message="Skill 步骤必须是对象。")]
            if step.get("stage") == "retrieve_context":
                if set(step).difference({"stage", "mode", "budget"}):
                    return [RegistryValidationError(code="invalid_context_step", message="上下文检索步骤不能携带可执行引用。")]
                continue
            reference = (step.get("component_type", ""), step.get("component_id", ""))
            if reference not in published_lookup:
                return [RegistryValidationError(code="dependency_not_published", message="Skill 步骤必须引用已发布组件。")]
    if draft.component_type == "tool":
        if (draft.config.get("implementation_ref") or draft.config.get("asset_ref")) not in _SUPPORTED_ASSETS["tool"]:
            return [RegistryValidationError(code="unsupported_implementation_ref", message="只能选择 Sophie 已注册的 Tool 实现。")]
        if draft.config.get("confirmation_policy", "auto") not in _CONFIRMATION_POLICIES:
            return [RegistryValidationError(code="invalid_confirmation_policy", message="Tool 确认策略无效。")]
        try:
            timeout_ms = int(draft.config.get("timeout_ms", 0))
        except (TypeError, ValueError):
            timeout_ms = 0
        if not 100 <= timeout_ms <= 60000:
            return [RegistryValidationError(code="invalid_timeout", message="Tool 超时必须在 100 到 60000 毫秒之间。")]
    if draft.component_type == "mcp":
        server_id = draft.config.get("server_definition_id")
        if server_id not in _MCP_TOOL_CATALOG:
            return [RegistryValidationError(code="unsupported_mcp_server", message="只能选择 Sophie 已审核并固定实现的 MCP Server。")]
        root = str(draft.config.get("root_path", "")).strip()
        if not root or "\x00" in root:
            return [RegistryValidationError(code="invalid_mcp_root", message="请选择有效的授权目录。")]
        tools = draft.config.get("enabled_tools", ())
        if not isinstance(tools, (list, tuple)) or any(not isinstance(tool, str) or not tool for tool in tools):
            return [RegistryValidationError(code="invalid_mcp_allowlist", message="MCP 必须配置明确的工具白名单。")]
        if not set(tools).issubset(_MCP_TOOL_CATALOG[server_id]):
            return [RegistryValidationError(code="mcp_tool_not_found", message="连接包含未获支持的 MCP Tool。")]
        if draft.config.get("confirmation_policy", "confirm_writes") not in _CONFIRMATION_POLICIES:
            return [RegistryValidationError(code="invalid_confirmation_policy", message="MCP 确认策略无效。")]
        try:
            timeout_ms = int(draft.config.get("timeout_ms", 10000))
        except (TypeError, ValueError):
            timeout_ms = 0
        if not 100 <= timeout_ms <= 60000:
            return [RegistryValidationError(code="invalid_timeout", message="MCP 超时必须在 100 到 60000 毫秒之间。")]
    return []


def compose_prompts(
    snapshot: RegistrySnapshot,
    request_scope: RequestScope,
    component_ids: tuple[str, ...] | None = None,
) -> PromptComposition:
    """Compatibility facade for callers not yet on the runtime pipeline.

    Historically this function let any matching user prompt replace every
    system prompt.  It now delegates to the single composer and retains the
    public return type, so existing HTTP/SSE call paths need no migration.
    """
    return prompt_composer.compose_registry(snapshot, request_scope, component_ids)


def safe_draft_test(draft: RegistryComponentDraft, published_lookup: dict[tuple[str, str], object]) -> dict[str, Any]:
    errors = validate_draft(draft, published_lookup)
    if errors:
        return {"ok": False, "errors": [error.model_dump() for error in errors]}
    for step in draft.config.get("steps", []):
        if step.get("mode") not in ("simulate", "read_only"):
            raise ValueError("safe test only allows simulate or read_only steps")
    if draft.component_type == "mcp":
        from Sophie.mcp.client import client_for
        root = Path(str(draft.config["root_path"])).expanduser()
        if not root.exists() or not root.is_dir():
            return {
                "ok": False,
                "errors": [{
                    "code": "mcp_root_not_found",
                    "message": "授权目录不存在；连接测试不会自动创建目录。",
                }],
            }
        client = client_for(str(draft.config["server_definition_id"]), str(root), int(draft.config.get("timeout_ms", 10000)))
        try:
            tools = client.discover()
        except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
            return {
                "ok": False,
                "errors": [{"code": "mcp_connection_failed", "message": str(exc)}],
            }
        return {"ok": True, "mode": "connection", "connection_state": "ready", "discovered_tools": [
            {"name": item["name"], "description": item.get("description", ""), "input_schema": item.get("inputSchema", {}),
             "read_only": item.get("annotations", {}).get("readOnlyHint", False)} for item in tools
        ], "root_path": client.root_path}
    if draft.component_type == "tool":
        return {"ok": True, "mode": "contract", "implementation_ref": draft.config.get("implementation_ref") or draft.config.get("asset_ref")}
    return {"ok": True, "mode": "safe"}
