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


def test_user_prompt_is_a_preference_and_cannot_replace_system_prompt():
    snapshot = RegistrySnapshot(snapshot_id="snapshot-a", components=(
        prompt("system-chat", "system", "system instructions"),
        prompt("user-chat", "user", "user instructions"),
    ))
    result = compose_prompts(snapshot, RequestScope(route="chat"))
    assert result.prompt_ids == ("system-chat", "user-chat")
    assert result.content == "system instructions\n\nuser instructions"


def test_prompt_composer_has_fixed_segment_order_and_rejects_user_stage_override():
    snapshot = RegistrySnapshot(snapshot_id="snapshot-a", components=(
        prompt("stage", "system", "stage", {"route": "chat"}),
        prompt("skill", "system", "skill", {"route": "chat", "skill": "writer"}).model_copy(update={"config": {"content": "skill", "segment": "skill", "scope": {"route": "chat"}}}),
        prompt("preference", "user", "preference"),
    ))
    result = compose_prompts(snapshot, RequestScope(route="chat"))
    assert result.prompt_ids == ("stage", "skill", "preference")
    override = prompt("bad", "user", "x").model_copy(update={"config": {"content": "x", "segment": "system_safety"}})
    assert validate_draft(override, {})[0].code == "protected_prompt_segment"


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


def test_accepts_only_fixed_stdio_mcp_with_explicit_tool_allowlist():
    valid = RegistryComponentDraft(
        component_id="mcp-local", component_type="mcp", origin="user", name="Local MCP",
        config={
            "server_definition_id": "sophie-local-files",
            "root_path": "/tmp/sophie-mcp-test",
            "enabled_tools": ["list_files", "read_text"],
            "confirmation_policy": "confirm_writes",
            "timeout_ms": 10000,
        },
    )
    assert validate_draft(valid, {}) == []
    arbitrary_server = valid.model_copy(update={"config": {**valid.config, "server_definition_id": "run-any-command"}})
    assert validate_draft(arbitrary_server, {})[0].code == "unsupported_mcp_server"
    overbroad = valid.model_copy(update={"config": {**valid.config, "enabled_tools": ["list_files", "shell"]}})
    assert validate_draft(overbroad, {})[0].code == "mcp_tool_not_found"
