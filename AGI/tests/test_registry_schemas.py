import pytest

from AGI.registry.schemas import RegistryComponentDraft, RequestScope, RegistrySnapshot
from AGI.registry.validation import compose_prompts, safe_draft_test, validate_draft


def prompt(component_id, origin, content, scope=None):
    return RegistryComponentDraft(
        component_id=component_id,
        component_type="prompt",
        origin=origin,
        name=component_id,
        config={"content": content, "scope": scope or {"route": "chat"}},
    )


def test_a1_user_prompt_replaces_matching_system_prompt():
    snapshot = RegistrySnapshot(snapshot_id="snapshot-a", components=(
        prompt("system-chat", "system", "system instructions"),
        prompt("user-chat", "user", "user instructions"),
    ))
    result = compose_prompts(snapshot, RequestScope(route="chat"))
    assert result.prompt_ids == ("user-chat",)
    assert result.content == "user instructions"


def test_rejects_secret_bearing_configuration_key():
    draft = RegistryComponentDraft(
        component_id="provider-cloud",
        component_type="provider",
        origin="user",
        name="Cloud",
        config={"asset_ref": "qwen", "api_token": "never-store-me"},
    )
    assert validate_draft(draft, {})[0].code == "secret_field_forbidden"


def test_rejects_unknown_runtime_asset_reference():
    draft = RegistryComponentDraft(component_id="tool-custom", component_type="tool", origin="user", name="Custom", config={"asset_ref": "arbitrary-command"})
    assert validate_draft(draft, {})[0].code == "unsupported_asset_ref"


def test_skill_requires_published_dependencies():
    draft = RegistryComponentDraft(
        component_id="skill-news",
        component_type="skill",
        origin="user",
        name="News",
        config={"input_schema": {}, "output_schema": {}, "steps": [{"component_type": "prompt", "component_id": "missing", "mode": "simulate"}]},
    )
    assert validate_draft(draft, {})[0].code == "dependency_not_published"


def test_safe_skill_test_refuses_write_step():
    draft = RegistryComponentDraft(
        component_id="skill-write",
        component_type="skill",
        origin="user",
        name="Write",
        config={"input_schema": {}, "output_schema": {}, "steps": [{"component_type": "tool", "component_id": "files", "mode": "write"}]},
    )
    with pytest.raises(ValueError, match="safe test"):
        safe_draft_test(draft, {("tool", "files"): object()})


def test_accepts_only_allowlisted_read_only_mcp_baseline():
    valid = RegistryComponentDraft(
        component_id="mcp-local", component_type="mcp", origin="user", name="Local MCP",
        config={"asset_ref": "sophie-local-readonly", "mode": "read_only", "allowed_tools": ["weather"]},
    )
    assert validate_draft(valid, {}) == []
    writable = valid.model_copy(update={"config": {**valid.config, "mode": "write"}})
    assert validate_draft(writable, {})[0].code == "mcp_read_only_required"
