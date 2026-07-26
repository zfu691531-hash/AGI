from AGI.registry.runtime import build_code_default_snapshot
from AGI.registry.stage_prompt_resolver import StagePromptResolver


def test_code_default_exposes_locked_runtime_stage_prompts_for_inspection():
    snapshot = build_code_default_snapshot()
    prompts = {item.component_id: item for item in snapshot.components if item.component_type == "prompt"}
    assert {"default-chat", "knowledge-citation-policy", "memory-extractor-policy", "memory-verifier-policy", "memory-critic-policy"}.issubset(prompts)
    assert all(item.origin == "system" and item.config["locked"] for item in prompts.values())


def test_stage_resolver_refuses_user_or_unlocked_override_and_uses_code_fallback():
    snapshot = build_code_default_snapshot().model_copy(update={
        "components": tuple(item.model_copy(update={"origin": "user"}) if item.component_id == "memory-extractor-policy" else item for item in build_code_default_snapshot().components),
    })
    resolved = StagePromptResolver(snapshot).resolve("memory-extractor-policy", "safe code contract")
    assert resolved.content == "safe code contract"
    assert resolved.version_id == "code-fallback"
