from AGI.agents.schemas import AgentDraft, AgentVersion
from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.registry.validation import validate_draft
from AGI.services.agent_runtime import ResolvedAgent
from AGI.services.skill_pipeline import SkillPipeline
from AGI.services.tool_gateway import ToolGateway
from AGI.skills.defaults import build_default_skill_registry


def component(component_id, component_type, config):
    return RegistryComponentDraft(component_id=component_id, component_type=component_type,
                                  origin="system", name=component_id, config=config)


def test_skill_recipe_rejects_code_loops_and_out_of_order_stages():
    draft = component("unsafe", "skill", {"steps": [
        {"stage": "prompt"}, {"stage": "retrieve_context"}, {"stage": "tool"}, {"stage": "format_output"},
    ]})
    assert validate_draft(draft, {})[0].code == "unsupported_skill_pipeline"

    context = component("unsafe-context", "skill", {"steps": [
        {"stage": "retrieve_context", "command": "rm -rf /"}, {"stage": "prompt"},
        {"stage": "tool"}, {"stage": "format_output"},
    ]})
    assert validate_draft(context, {})[0].code == "invalid_context_step"


def test_bounded_recipe_keeps_context_as_provider_and_traces_all_stages():
    prompt = component("prompt", "prompt", {"content": "请求：{request}\n上下文：{context}"})
    calculator = component("calculator-tool", "tool", {"implementation_ref": "calculator"})
    formatter = component("formatter", "tool", {})
    recipe = component("recipe", "skill", {"steps": [
        {"stage": "retrieve_context", "budget": 30},
        {"stage": "prompt", "component_type": "prompt", "component_id": "prompt"},
        {"stage": "tool", "component_type": "tool", "component_id": "calculator-tool", "operation": "calculator"},
        {"stage": "format_output", "component_type": "tool", "component_id": "formatter"},
    ]})
    snapshot = RegistrySnapshot(snapshot_id="s", components=(prompt, calculator, formatter, recipe),
                                component_versions={})
    agent = AgentVersion(**AgentDraft(agent_id="agent-a", name="a", personality={"instructions": "safe"}, test_cases=("x",)).model_dump(),
                         version_id="a1", version_number=1, component_versions={}, published_at="2026-07-24T00:00:00Z")
    resolved = ResolvedAgent(agent, (), (), ("calculator-tool",), (), {}, snapshot)

    result = SkillPipeline(build_default_skill_registry(), ToolGateway()).execute(
        recipe, user_id="u", session_uuid="s", message_uuid="m", user_text="计算：2+3", context_text="approved", 
        resolved=resolved, snapshot=snapshot, registry_trace={}, permission_mode="unset",
    )

    assert result.text.endswith("= 5")
    assert [step["title"] for step in result.steps] == [
        "Skill · retrieve_context", "Skill · prompt", "Tool · calculator", "Skill · format_output",
    ]
    assert result.steps[0]["context_provider"] is True
