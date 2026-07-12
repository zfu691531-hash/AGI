from AGI.agents.runtime import AgentRuntime
from AGI.agents.schemas import AgentVersion
from AGI.main import restore_published_agents


def _version(agent_id="writing-agent"):
    return AgentVersion(
        agent_id=agent_id, name="写作助手", personality={"instructions": "安全写作"},
        test_cases=("测试",), status="published", version_id=f"{agent_id}-v1", version_number=1,
        component_versions={}, published_at="2026-07-12T00:00:00+00:00",
    )


def test_restart_restores_valid_published_agents_and_skips_bad_runtime_entries(caplog):
    good = _version()
    bad = _version("bad-agent")

    class Store:
        def published_versions(self):
            return [bad, good]

    class Runtime(AgentRuntime):
        def load(self, version):
            if version.agent_id == "bad-agent":
                raise ValueError("invalid recipe")
            super().load(version)

    runtime = Runtime()
    assert restore_published_agents(Store(), runtime) == 1
    assert runtime.pin("writing-agent").version_id == "writing-agent-v1"
    assert "bad-agent" in caplog.text
