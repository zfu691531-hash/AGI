import pytest

from AGI.agents.runtime import AgentRuntime
from AGI.agents.schemas import AgentPersonality, AgentVersion
from AGI.models.schemas import ChatRequest
from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot, RequestScope
from AGI.registry.validation import compose_prompts
from AGI.services.agent_runtime import AgentRequestRuntime
from AGI.services.chat_service import AGIChatService
from Sophie.desktop.contracts import ProcessingRoute, RequestKind, RouteDecision


@pytest.fixture
def registry_snapshot():
    return RegistrySnapshot(
        snapshot_id="snapshot-1",
        components=(
            RegistryComponentDraft(
                component_id="writing-prompt",
                component_type="prompt",
                origin="user",
                name="写作提示",
                config={"content": "只输出定稿。", "scope": {"agent": "writing-agent"}},
            ),
            RegistryComponentDraft(
                component_id="other-prompt",
                component_type="prompt",
                origin="user",
                name="其他提示",
                config={"content": "不应使用。", "scope": {}},
            ),
            RegistryComponentDraft(
                component_id="news_research",
                component_type="skill",
                origin="system",
                name="新闻检索",
                config={"steps": []},
            ),
        ),
        component_versions={
            "writing-prompt": "prompt-version-1",
            "other-prompt": "prompt-version-other",
            "news_research": "skill-version-1",
        },
    )


@pytest.fixture
def agent_version():
    return AgentVersion(
        agent_id="writing-agent",
        name="写作 Agent",
        description="",
        avatar="bot",
        status="published",
        personality=AgentPersonality(
            instructions="清晰写作",
            tone="professional",
            answer_density="brief",
        ),
        prompt_version_ids=("prompt-version-1",),
        skill_version_ids=("skill-version-1",),
        test_cases=("写摘要",),
        version_id="agent-version-1",
        version_number=1,
        component_versions={
            "writing-prompt": "prompt-version-1",
            "news_research": "skill-version-1",
        },
        published_at="2026-07-12T00:00:00+00:00",
    )


@pytest.fixture
def runtime(agent_version):
    published = AgentRuntime()
    published.load(agent_version)
    return AgentRequestRuntime(published)


def test_no_agent_keeps_default_sophie_messages(runtime, registry_snapshot):
    messages = [{"role": "user", "content": "你好"}]

    resolved = runtime.resolve(None, registry_snapshot)

    assert resolved.agent_version is None
    assert runtime.apply_to_messages(messages, resolved, registry_snapshot) is messages
    assert resolved.trace == {}


def test_selected_agent_adds_personality_and_resolves_fixed_components(runtime, registry_snapshot):
    resolved = runtime.resolve("writing-agent", registry_snapshot)
    messages = runtime.apply_to_messages(
        [{"role": "user", "content": "写摘要"}], resolved, registry_snapshot,
    )

    assert messages[0]["role"] == "system"
    assert "清晰写作" in messages[0]["content"]
    assert resolved.prompt_component_ids == ("writing-prompt",)
    assert resolved.skill_component_ids == ("news_research",)
    assert resolved.trace == {
        "agent_id": "writing-agent",
        "agent_name": "写作 Agent",
        "agent_version_id": "agent-version-1",
        "component_versions": {
            "writing-prompt": "prompt-version-1",
            "news_research": "skill-version-1",
        },
    }


def test_unknown_or_unpublished_agent_is_rejected(runtime, registry_snapshot):
    with pytest.raises(ValueError, match="agent_not_published"):
        runtime.resolve("missing", registry_snapshot)


def test_agent_component_version_must_exist_in_pinned_snapshot(agent_version, registry_snapshot):
    published = AgentRuntime()
    published.load(agent_version.model_copy(update={"prompt_version_ids": ("missing-version",)}))

    with pytest.raises(ValueError, match="component_version_missing"):
        AgentRequestRuntime(published).resolve("writing-agent", registry_snapshot)


def test_agent_scope_and_fixed_prompt_ids_exclude_other_matching_prompts(runtime, registry_snapshot):
    resolved = runtime.resolve("writing-agent", registry_snapshot)

    composition = compose_prompts(
        registry_snapshot,
        RequestScope(route="chat", agent="writing-agent"),
        component_ids=resolved.prompt_component_ids,
    )

    assert composition.prompt_ids == ("writing-prompt",)
    assert composition.content == "只输出定稿。"


def test_absent_component_scope_key_remains_a_wildcard(registry_snapshot):
    composition = compose_prompts(
        registry_snapshot,
        RequestScope(route="chat", agent="writing-agent"),
    )

    assert "other-prompt" in composition.prompt_ids


def test_chat_and_agent_api_share_the_published_agent_runtime():
    from AGI.agents.runtime import agent_runtime as shared_runtime
    from AGI.api.agent_router import agent_runtime as api_runtime

    service = AGIChatService()

    assert api_runtime is shared_runtime
    assert service.agent_request_runtime.agent_runtime is shared_runtime


def test_system_message_order_is_safety_then_personality_then_registry(runtime, registry_snapshot):
    resolved = runtime.resolve("writing-agent", registry_snapshot)
    decision = RouteDecision(
        kind=RequestKind.REALTIME_SEARCH,
        route=ProcessingRoute.CLOUD_SEARCH,
        safe_text="搜索新闻",
    )
    messages = AGIChatService._apply_registry_prompts(
        [{"role": "user", "content": "搜索新闻"}],
        registry_snapshot,
        decision,
        agent_id="writing-agent",
        component_ids=resolved.prompt_component_ids,
    )
    messages = runtime.apply_to_messages(messages, resolved, registry_snapshot)
    messages = AGIChatService._prepare_cloud_messages(messages, decision)

    assert [item["role"] for item in messages[:3]] == ["system", "system", "system"]
    assert "实时搜索请求" in messages[0]["content"]
    assert "清晰写作" in messages[1]["content"]
    assert messages[2]["content"] == "只输出定稿。"


def test_agent_skill_selection_is_restricted_to_fixed_components():
    class Router:
        def route(self, message, context):
            return ["news_research", "weather"]

    class Executor:
        def execute(self, names, context):
            return names

    service = AGIChatService.__new__(AGIChatService)
    service.skill_router = Router()
    service.skill_executor = Executor()

    selected = service._execute_skills(
        "u1", "s1", "m1", ChatRequest(message="最新新闻"),
        is_online_search=True,
        allowed_skill_ids=("news_research",),
    )

    assert selected == ["news_research"]
