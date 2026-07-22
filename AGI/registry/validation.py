from typing import Any

from AGI.registry.schemas import PromptComposition, RegistryComponentDraft, RegistrySnapshot, RegistryValidationError, RequestScope

_SECRET_TOKENS = ("password", "token", "cookie", "verification", "credential", "secret", "api_key")
_SUPPORTED_ASSETS = {
    "model": {"qwen3:8b"},
    "provider": {"ollama"},
    "router": {"sophie-router"},
    "tool": {"weather"},
    "mcp": {"sophie-local-readonly"},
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
    if draft.component_type in _SUPPORTED_ASSETS and draft.config.get("asset_ref") not in _SUPPORTED_ASSETS[draft.component_type]:
        return [RegistryValidationError(code="unsupported_asset_ref", message="只能选择 Sophie 已支持的运行资产。")]
    if draft.component_type == "skill":
        for step in draft.config.get("steps", []):
            reference = (step.get("component_type", ""), step.get("component_id", ""))
            if reference not in published_lookup:
                return [RegistryValidationError(code="dependency_not_published", message="Skill 步骤必须引用已发布组件。")]
    if draft.component_type == "mcp":
        if draft.config.get("mode") != "read_only":
            return [RegistryValidationError(code="mcp_read_only_required", message="MCP 基线只允许只读模式。")]
        tools = draft.config.get("allowed_tools", [])
        if not isinstance(tools, list) or any(not isinstance(tool, str) or not tool for tool in tools):
            return [RegistryValidationError(code="invalid_mcp_allowlist", message="MCP 必须配置明确的工具白名单。")]
    return []


def _matches(scope: dict[str, Any], request: RequestScope) -> bool:
    return all(value in (None, "", getattr(request, key, None)) for key, value in scope.items())


def compose_prompts(
    snapshot: RegistrySnapshot,
    request_scope: RequestScope,
    component_ids: tuple[str, ...] | None = None,
) -> PromptComposition:
    allowed = set(component_ids) if component_ids is not None else None
    prompts = [
        item for item in snapshot.components
        if item.component_type == "prompt"
        and (allowed is None or item.component_id in allowed)
        and _matches(item.config.get("scope", {}), request_scope)
    ]
    user_prompts = [item for item in prompts if item.origin == "user"]
    selected = user_prompts or [item for item in prompts if item.origin == "system"]
    return PromptComposition(prompt_ids=tuple(item.component_id for item in selected), content="\n\n".join(item.config["content"] for item in selected))


def safe_draft_test(draft: RegistryComponentDraft, published_lookup: dict[tuple[str, str], object]) -> dict[str, Any]:
    errors = validate_draft(draft, published_lookup)
    if errors:
        return {"ok": False, "errors": [error.model_dump() for error in errors]}
    for step in draft.config.get("steps", []):
        if step.get("mode") not in ("simulate", "read_only"):
            raise ValueError("safe test only allows simulate or read_only steps")
    return {"ok": True, "mode": "safe"}
