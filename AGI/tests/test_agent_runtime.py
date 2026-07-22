from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult
from AGI.skills.core.executor import SkillExecutor
from AGI.skills.core.registry import SkillRegistry
from Sophie.agent.runtime import SophieAgentLoop
from Sophie.mcp.gateway import LocalMCPGateway


class ObservingSkill(BaseSkill):
    def __init__(self, name, calls, success=True):
        self.name = name
        self.display_name = name
        self.calls = calls
        self.success = success

    def run(self, context):
        self.calls.append((self.name, list(context.metadata.get("skill_results", []))))
        return SkillResult(skill_name=self.name, title=self.name, content="private observation", success=self.success)


def context():
    return SkillContext(user_id="u1", session_uuid="s1", message_uuid="m1", user_input="run")


def test_agent_replans_after_each_observation_and_audits_without_content():
    calls = []
    registry = SkillRegistry()
    registry.register(ObservingSkill("first", calls))
    registry.register(ObservingSkill("second", calls))
    loop = SophieAgentLoop(LocalMCPGateway(registry, SkillExecutor(registry)))

    run = loop.run(context(), ["first", "second"])

    assert [item.skill_name for item in run.results] == ["first", "second"]
    assert calls[1][1][0]["skill_name"] == "first"
    assert run.trace["iterations"] == 2
    assert run.trace["calls"][0]["transport"] == "mcp"
    assert "private observation" not in str(run.trace)


def test_agent_stops_after_failed_observation():
    calls = []
    registry = SkillRegistry()
    registry.register(ObservingSkill("first", calls, success=False))
    registry.register(ObservingSkill("second", calls))
    loop = SophieAgentLoop(LocalMCPGateway(registry, SkillExecutor(registry)))

    run = loop.run(context(), ["first", "second"])

    assert [item.skill_name for item in run.results] == ["first"]
    assert run.trace["stop_reason"] == "tool_failed"


def test_mcp_gateway_rejects_tools_outside_allowlist():
    registry = SkillRegistry()
    registry.register(ObservingSkill("safe", []))
    loop = SophieAgentLoop(LocalMCPGateway(registry, SkillExecutor(registry), allowed_tools={"safe"}))

    run = loop.run(context(), ["shell"])

    assert run.results[0].success is False
    assert run.results[0].error_msg == "mcp_tool_not_allowed"
