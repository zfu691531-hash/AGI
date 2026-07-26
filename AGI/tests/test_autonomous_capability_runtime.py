import json
from types import SimpleNamespace

from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.services.agent_runtime import ResolvedAgent
from AGI.services.autonomous_capability_runtime import AutonomousCapabilityRuntime, CapabilityBinding, CapabilityLearningService
from AGI.registry.runtime import RegistryRuntime
from AGI.registry.service import InMemoryRegistryStore, RegistryService
from AGI.skills.defaults import build_default_skill_registry


class FakeCompletions:
    def __init__(self, messages):
        self.messages = list(messages)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=self.messages.pop(0))])


class FakeProvider:
    model_name = "fake-agent-model"

    def __init__(self, messages):
        self._client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions(messages)))


class NoopLearning:
    def __init__(self):
        self.observed = None

    def observe(self, user_text, bindings, snapshot):
        self.observed = [item.operation for item in bindings]
        return {"component_id": "learned-test", "status": "draft_created", "review_required": True}


def call(name, arguments, call_id):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=json.dumps(arguments, ensure_ascii=False)))


def test_model_directs_multiple_capabilities_observes_results_and_learns_draft():
    text_stats = RegistryComponentDraft(component_id="text_stats", component_type="skill", origin="system", name="文本统计",
                                        config={"implementation_ref": "text_stats", "description": "统计文本"})
    calculator = RegistryComponentDraft(component_id="calculator-tool", component_type="tool", origin="system", name="安全计算",
                                        config={"implementation_ref": "calculator", "description": "安全计算"})
    snapshot = RegistrySnapshot(snapshot_id="snap", components=(text_stats, calculator),
                                component_versions={"text_stats": "v1", "calculator-tool": "v2"})
    provider = FakeProvider([
        SimpleNamespace(content=None, tool_calls=[call("sophie_skill_text_stats_0", {"input": "统计字数：你好 Sophie"}, "c1"),
                                                  call("sophie_tool_calculator_1", {"expression": "(2 + 3) * 4"}, "c2")]),
        SimpleNamespace(content="统计和计算都完成了。", tool_calls=[]),
    ])
    learning = NoopLearning()
    runtime = AutonomousCapabilityRuntime(build_default_skill_registry(), learning=learning)
    resolved = ResolvedAgent(None, (), (), (), (), {}, snapshot)

    result = runtime.run(provider, "u1", "s1", "m1", "统计这段文字并计算结果", resolved, snapshot, {})

    assert result.answer == "统计和计算都完成了。"
    assert [step["title"] for step in result.skill_runs[:2]] == ["Skill · text_stats", "Tool · calculator"]
    assert result.skill_runs[-1]["title"] == "Agent · 沉淀可复用流程"
    assert learning.observed == ["text_stats", "calculator"]
    second_messages = provider._client.chat.completions.requests[1]["messages"]
    assert [item["role"] for item in second_messages[-2:]] == ["tool", "tool"]


def test_planner_never_receives_authentication_values_from_user_or_tool():
    calculator = RegistryComponentDraft(
        component_id="calculator-tool",
        component_type="tool",
        origin="system",
        name="安全计算",
        config={"implementation_ref": "calculator", "description": "安全计算"},
    )
    snapshot = RegistrySnapshot(
        snapshot_id="snap",
        components=(calculator,),
        component_versions={"calculator-tool": "v1"},
    )
    provider = FakeProvider([
        SimpleNamespace(
            content=None,
            tool_calls=[call("sophie_tool_calculator_0", {"expression": "1 + 1"}, "c1")],
        ),
        SimpleNamespace(content="已安全处理。", tool_calls=[]),
    ])
    runtime = AutonomousCapabilityRuntime(build_default_skill_registry(), learning=NoopLearning())
    runtime._execute = lambda *_args, **_kwargs: (
        "计算结果 2；token: tool-secret-value",
        [],
        [],
    )

    result = runtime.run(
        provider,
        "u1",
        "s1",
        "m1",
        "计算 1 + 1，密码: user-secret-value",
        ResolvedAgent(None, (), (), (), (), {}, snapshot),
        snapshot,
        {},
    )

    assert result.answer == "已安全处理。"
    model_payload = str(provider._client.chat.completions.requests)
    assert "user-secret-value" not in model_payload
    assert "tool-secret-value" not in model_payload
    assert "[密码_1]" in model_payload
    assert "[Token_1]" in model_payload


def test_no_model_tool_call_falls_back_to_normal_chat_path():
    calculator = RegistryComponentDraft(component_id="calculator-tool", component_type="tool", origin="system", name="安全计算",
                                        config={"implementation_ref": "calculator", "description": "安全计算"})
    snapshot = RegistrySnapshot(snapshot_id="snap", components=(calculator,), component_versions={"calculator-tool": "v1"})
    provider = FakeProvider([SimpleNamespace(content="普通回答", tool_calls=[])])
    runtime = AutonomousCapabilityRuntime(build_default_skill_registry(), learning=NoopLearning())

    assert runtime.run(provider, "u1", "s1", "m1", "你好", ResolvedAgent(None, (), (), (), (), {}, snapshot), snapshot, {}) is None


def test_planner_gate_only_runs_when_a_bound_capability_matches():
    text_stats = RegistryComponentDraft(
        component_id="text_stats",
        component_type="skill",
        origin="system",
        name="文本统计",
        config={"implementation_ref": "text_stats", "description": "统计文本"},
    )
    calculator = RegistryComponentDraft(
        component_id="calculator-tool",
        component_type="tool",
        origin="system",
        name="安全计算",
        config={"implementation_ref": "calculator"},
    )
    snapshot = RegistrySnapshot(
        snapshot_id="snap",
        components=(text_stats, calculator),
        component_versions={"text_stats": "v1", "calculator-tool": "v2"},
    )
    runtime = AutonomousCapabilityRuntime(build_default_skill_registry())
    resolved = ResolvedAgent(None, (), (), (), (), {}, snapshot)

    assert runtime.has_relevant_binding(
        "请依据知识库回答 M3-Embedding 支持什么检索功能",
        resolved,
        snapshot,
    ) is False
    assert runtime.has_relevant_binding("统计这段文字的字数", resolved, snapshot) is True
    assert runtime.relevant_binding_count(
        "统计这段文字并计算总数",
        resolved,
        snapshot,
    ) == 2


def test_successful_multi_step_trajectory_becomes_review_only_skill_draft():
    first = RegistryComponentDraft(component_id="calculator-tool", component_type="tool", origin="system", name="计算",
                                   config={"implementation_ref": "calculator"})
    second = RegistryComponentDraft(component_id="datetime-tool", component_type="tool", origin="system", name="时间",
                                    config={"implementation_ref": "datetime"})
    snapshot = RegistrySnapshot(snapshot_id="snap", components=(first, second),
                                component_versions={"calculator-tool": "v1", "datetime-tool": "v2"})
    store = InMemoryRegistryStore(snapshot)
    service = RegistryService(store, RegistryRuntime(snapshot))
    learning = CapabilityLearningService(lambda: service)
    bindings = [
        CapabilityBinding("a", "calculator-tool", "tool", "calculator", "", {}),
        CapabilityBinding("b", "datetime-tool", "tool", "datetime", "", {}),
    ]

    learned = learning.observe("计算并告诉我当前时间", bindings, snapshot)

    draft = service.get_draft(learned["component_id"])
    assert learned["status"] == "draft_created"
    assert draft.origin == "user"
    assert draft.config["review_required"] is True
    assert draft.config["generated_by"] == "sophie-agent-loop"
    assert [(step["component_type"], step["component_id"]) for step in draft.config["steps"]] == [
        ("tool", "calculator-tool"), ("tool", "datetime-tool")]
    assert "code" not in draft.config and "command" not in draft.config
