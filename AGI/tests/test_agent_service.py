import hashlib
import json
import threading
from types import SimpleNamespace

from AGI.agents.runtime import AgentRuntime
from AGI.agents.schemas import AgentDraft, AgentTestResult, AgentVersion
from AGI.agents.service import AgentService, InMemoryAgentStore, MySQLAgentStore
from AGI.models.db.agent import AGIAgentProfile, AGIAgentTestRun


def draft(**changes):
    values = {
        "agent_id": "writing-agent",
        "name": "写作助手",
        "personality": {"instructions": "清晰写作"},
        "prompt_version_ids": ("prompt-v1",),
        "skill_version_ids": ("skill-v1",),
        "test_cases": ("写摘要",),
    }
    values.update(changes)
    return AgentDraft(**values)


def test_publish_pins_exact_component_versions():
    store = InMemoryAgentStore(component_versions={"prompt-v1": "prompt", "skill-v1": "skill"})
    runtime = AgentRuntime()
    service = AgentService(store, runtime)
    service.save_draft(draft())
    assert service.test_draft("writing-agent").ok is True
    result = service.publish("writing-agent")
    assert result.applied is True
    assert result.version.status == "published"
    assert runtime.pin("writing-agent").component_versions == {
        "prompt-v1": "prompt-v1",
        "skill-v1": "skill-v1",
    }


def test_publish_rejects_missing_or_untested_components():
    store = InMemoryAgentStore(component_versions={"prompt-v1": "prompt"})
    service = AgentService(store, AgentRuntime())
    service.save_draft(draft())
    assert service.publish("writing-agent").error == "agent_test_required"
    tested = service.test_draft("writing-agent")
    assert tested.errors[0]["code"] == "component_version_missing"


def test_publish_requires_passing_test_for_unchanged_draft():
    store = InMemoryAgentStore(component_versions={"prompt-v1": "prompt", "skill-v1": "skill"})
    service = AgentService(store, AgentRuntime())
    service.save_draft(draft())
    assert service.test_draft("writing-agent").ok is True
    service.save_draft(draft(name="已修改"))
    assert service.publish("writing-agent").error == "agent_test_required"


def test_publish_restores_previous_runtime_when_store_commit_fails():
    class FailingStore(InMemoryAgentStore):
        def apply_version(self, version):
            raise RuntimeError("database unavailable")

    previous = AgentVersion(
        **draft().model_dump(), version_id="old", version_number=1,
        component_versions={"prompt-v1": "prompt-v1", "skill-v1": "skill-v1"},
        published_at="2026-07-12T00:00:00+00:00",
    )
    runtime = AgentRuntime()
    runtime.load(previous)
    store = FailingStore(component_versions={"prompt-v1": "prompt", "skill-v1": "skill"})
    service = AgentService(store, runtime)
    service.save_draft(draft())
    service.test_draft("writing-agent")
    assert service.publish("writing-agent").error == "agent_commit_failed"
    assert runtime.pin("writing-agent").version_id == "old"


def test_first_publish_commit_failure_removes_runtime_version():
    class FailingStore(InMemoryAgentStore):
        def apply_version(self, version):
            raise RuntimeError("database unavailable")

    runtime = AgentRuntime()
    store = FailingStore(component_versions={"prompt-v1": "prompt", "skill-v1": "skill"})
    service = AgentService(store, runtime)
    service.save_draft(draft())
    service.test_draft("writing-agent")
    assert service.publish("writing-agent").error == "agent_commit_failed"
    try:
        runtime.pin("writing-agent")
    except KeyError:
        pass
    else:
        raise AssertionError("failed first publish left a runtime version behind")


def test_rollback_creates_new_version_without_changing_history():
    store = InMemoryAgentStore(component_versions={"prompt-v1": "prompt", "skill-v1": "skill"})
    runtime = AgentRuntime()
    service = AgentService(store, runtime)
    service.save_draft(draft())
    service.test_draft("writing-agent")
    first = service.publish("writing-agent").version
    rolled_back = service.rollback("writing-agent", first.version_id)
    assert rolled_back.applied is True
    assert rolled_back.version.version_number == 2
    assert rolled_back.version.version_id != first.version_id
    assert store.get_version(first.version_id) == first


def test_mysql_test_result_json_contains_exact_draft_fingerprint(monkeypatch):
    captured = {}

    def save(row):
        captured["payload"] = json.loads(row.result_json)
        return 1

    monkeypatch.setattr(AGIAgentTestRun, "save", save)
    item = draft()
    fingerprint = hashlib.sha256(item.model_dump_json().encode()).hexdigest()
    MySQLAgentStore().save_test_result("writing-agent", AgentTestResult(ok=True), fingerprint)
    assert captured["payload"]["fingerprint"] == fingerprint


def test_mysql_drafts_use_profile_lifecycle_status(monkeypatch):
    row = SimpleNamespace(draft_json=draft().model_dump_json(), status="published")
    monkeypatch.setattr(AGIAgentProfile, "get_all", lambda **kwargs: [row])
    assert MySQLAgentStore().list_drafts()[0].status == "published"


def test_runtime_pin_returns_deep_copy_during_concurrent_access():
    runtime = AgentRuntime()
    version = AgentVersion(
        **draft().model_dump(), version_id="v1", version_number=1,
        component_versions={"prompt-v1": "prompt-v1"}, published_at="now",
    )
    errors = []

    def exercise():
        try:
            for _ in range(100):
                runtime.load(version)
                pinned = runtime.pin("writing-agent")
                pinned.component_versions["prompt-v1"] = "mutated"
                assert runtime.pin("writing-agent").component_versions["prompt-v1"] == "prompt-v1"
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=exercise) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
