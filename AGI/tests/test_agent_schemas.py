from pydantic import ValidationError
import pytest

from AGI.agents.schemas import AgentDraft, AgentVersion


def valid_draft() -> AgentDraft:
    return AgentDraft(
        agent_id="writing-agent",
        name="写作助手",
        description="帮助整理中文内容",
        avatar="sparkles",
        status="draft",
        personality={"instructions": "清晰、自然", "tone": "calm", "answer_density": "balanced"},
        model_policy={"route_preference": "auto"},
        prompt_version_ids=("prompt-version-1",),
        skill_version_ids=("skill-version-1",),
        test_cases=("把这段文字整理成摘要",),
    )


def test_agent_draft_requires_a_name_and_test_case():
    assert valid_draft().name == "写作助手"
    with pytest.raises(ValidationError):
        AgentDraft(**{**valid_draft().model_dump(), "test_cases": ()})


def test_agent_version_is_frozen():
    version = AgentVersion(
        **valid_draft().model_dump(), version_id="agent-version-1", version_number=1,
        component_versions={"prompt-version-1": "prompt-version-1", "skill-version-1": "skill-version-1"},
        published_at="2026-07-12T12:00:00+08:00",
    )
    with pytest.raises(ValidationError):
        version.name = "changed"
