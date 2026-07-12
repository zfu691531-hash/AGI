import hashlib
import json
import re
import threading
from types import SimpleNamespace
import pytest

from AGI.agents.runtime import AgentRuntime
from AGI.agents.schemas import AgentDraft, AgentTestResult, AgentVersion
from AGI.agents.service import AgentService, InMemoryAgentStore, MySQLAgentStore
from AGI.models.db.agent import AGIAgentProfile, AGIAgentTestRun, AGIAgentVersion
from AGI.models.db.registry import AGIRegistryVersion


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


def test_create_draft_generates_readable_bounded_slug_with_random_suffix():
    service = AgentService(InMemoryAgentStore(), AgentRuntime())

    created = service.create_draft("My Writing Helper")
    long_name = service.create_draft("A" * 100)

    assert re.fullmatch(r"my-writing-helper-[a-f0-9]{12}", created.agent_id)
    assert re.fullmatch(r"[a-z0-9][a-z0-9-]{2,99}", long_name.agent_id)
    assert len(long_name.agent_id) <= 100


def test_create_draft_uses_nonempty_fallback_slug_for_chinese_name():
    created = AgentService(InMemoryAgentStore(), AgentRuntime()).create_draft("写作助手")

    assert re.fullmatch(r"agent-[a-f0-9]{12}", created.agent_id)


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


def test_draft_rejects_component_versions_of_the_wrong_type():
    store = InMemoryAgentStore(component_versions={"prompt-v1": "skill", "skill-v1": "prompt"})
    service = AgentService(store, AgentRuntime())
    service.save_draft(draft())
    tested = service.test_draft("writing-agent")
    assert [error["code"] for error in tested.errors] == [
        "component_version_type_mismatch",
        "component_version_type_mismatch",
    ]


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


def test_mysql_save_draft_fallback_checks_authoritative_status(monkeypatch):
    item = draft()
    stale = SimpleNamespace(draft_json=item.model_dump_json(), status="published")
    row = SimpleNamespace(update=lambda **kwargs: False)
    calls = iter((row, stale))
    monkeypatch.setattr(AGIAgentProfile, "find_one_by", lambda **kwargs: next(calls))
    try:
        MySQLAgentStore().save_draft(item)
    except RuntimeError as exc:
        assert str(exc) == "agent_draft_write_failed"
    else:
        raise AssertionError("stale profile status was accepted")


def test_mysql_apply_version_rolls_back_when_profile_update_matches_no_row(monkeypatch):
    class Cursor:
        rowcount = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params):
            if sql.startswith("UPDATE"):
                self.rowcount = 0

    class Connection:
        def __init__(self):
            self.committed = False
            self.rolled_back = False

        def cursor(self):
            return Cursor()

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    class Transaction:
        def __init__(self, connection):
            self.connection = connection

        def __enter__(self):
            return self.connection

        def __exit__(self, *args):
            return False

    connection = Connection()
    db = SimpleNamespace(get_connection_for_transaction=lambda: Transaction(connection))
    monkeypatch.setattr(AGIAgentVersion, "get_db_connection", lambda: db)
    version = AgentVersion(
        **draft(status="published").model_dump(), version_id="v1", version_number=1,
        component_versions={"prompt-v1": "prompt-v1", "skill-v1": "skill-v1"}, published_at="now",
    )
    try:
        MySQLAgentStore().apply_version(version)
    except RuntimeError as exc:
        assert str(exc) == "agent_profile_update_failed"
    else:
        raise AssertionError("zero-row profile update was committed")
    assert connection.rolled_back is True
    assert connection.committed is False


def test_concurrent_publish_failure_cannot_remove_later_success():
    class CoordinatedStore(InMemoryAgentStore):
        def __init__(self):
            super().__init__({"prompt-v1": "prompt", "skill-v1": "skill"})
            self.first_apply_started = threading.Event()
            self.release_first_apply = threading.Event()
            self.apply_count = 0

        def apply_version(self, version):
            self.apply_count += 1
            if self.apply_count == 1:
                self.first_apply_started.set()
                self.release_first_apply.wait(timeout=2)
                raise RuntimeError("first commit failed")
            super().apply_version(version)

    store = CoordinatedStore()
    runtime = AgentRuntime()
    service = AgentService(store, runtime)
    service.save_draft(draft())
    service.test_draft("writing-agent")
    results = []
    first = threading.Thread(target=lambda: results.append(service.publish("writing-agent")))
    second = threading.Thread(target=lambda: results.append(service.publish("writing-agent")))
    first.start()
    assert store.first_apply_started.wait(timeout=1)
    second.start()
    store.release_first_apply.set()
    first.join()
    second.join()
    assert sorted(result.applied for result in results) == [False, True]
    assert runtime.pin("writing-agent").version_id == store.versions_for("writing-agent")[-1].version_id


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


def test_two_service_instances_share_the_same_agent_publish_lock():
    class Store(InMemoryAgentStore):
        def __init__(self):
            super().__init__({"prompt-v1": "prompt", "skill-v1": "skill"})
            self.first_apply = threading.Event()
            self.release = threading.Event()

        def apply_version(self, version):
            if not self.first_apply.is_set():
                self.first_apply.set()
                self.release.wait(timeout=2)
            super().apply_version(version)

    store = Store()
    runtime = AgentRuntime()
    first = AgentService(store, runtime)
    second = AgentService(store, runtime)
    first.save_draft(draft())
    first.test_draft("writing-agent")
    results = []
    threads = [threading.Thread(target=lambda service=service: results.append(service.publish("writing-agent"))) for service in (first, second)]
    for thread in threads:
        thread.start()
    assert store.first_apply.wait(timeout=1)
    store.release.set()
    for thread in threads:
        thread.join(timeout=3)
    assert len(store.versions["writing-agent"]) == 1
    assert runtime.pin("writing-agent").version_id == store.versions["writing-agent"][0].version_id


def test_agent_name_is_stripped_and_blank_is_rejected():
    assert AgentDraft.model_validate({**draft().model_dump(), "name": "  写作助手  "}).name == "写作助手"
    with pytest.raises(ValueError):
        AgentDraft.model_validate({**draft().model_dump(), "name": "   "})


def test_unrestorable_published_draft_is_not_listed_as_published():
    store = InMemoryAgentStore()
    store.save_draft(draft(status="published"))
    assert AgentService(store, AgentRuntime()).list_agents() == []


def test_publish_audits_component_id_to_version_id_mapping():
    class Store(InMemoryAgentStore):
        def component_version_details(self, version_ids):
            return {"prompt-v1": ("writing-prompt", "prompt"), "skill-v1": ("news-research", "skill")}

    store = Store({"prompt-v1": "prompt", "skill-v1": "skill"})
    service = AgentService(store, AgentRuntime())
    service.save_draft(draft())
    service.test_draft("writing-agent")
    assert service.publish("writing-agent").version.component_versions == {
        "writing-prompt": "prompt-v1", "news-research": "skill-v1",
    }


def test_save_test_and_publish_reject_two_versions_of_the_same_component():
    class Store(InMemoryAgentStore):
        def component_version_details(self, version_ids):
            details = {
                "prompt-v1": ("writing-prompt", "prompt"),
                "prompt-v2": ("writing-prompt", "prompt"),
                "skill-v1": ("news-research", "skill"),
            }
            return {item: details[item] for item in version_ids if item in details}

    store = Store({"prompt-v1": "prompt", "prompt-v2": "prompt", "skill-v1": "skill"})
    service = AgentService(store, AgentRuntime())
    conflicting = draft(prompt_version_ids=("prompt-v1", "prompt-v2"))
    with pytest.raises(ValueError, match="component_version_conflict"):
        service.save_draft(conflicting)
    store.save_draft(conflicting)
    tested = service.test_draft("writing-agent")
    assert tested.errors[0]["code"] == "component_version_conflict"
    assert service.publish("writing-agent").error == "component_version_conflict"


def test_mysql_component_resolver_returns_component_identity(monkeypatch):
    rows = {
        "prompt-v1": SimpleNamespace(content_json=json.dumps({"component_id": "writing-prompt", "component_type": "prompt"})),
        "prompt-v2": SimpleNamespace(content_json=json.dumps({"component_id": "writing-prompt", "component_type": "prompt"})),
    }
    monkeypatch.setattr(AGIRegistryVersion, "find_one_by", lambda version_id: rows.get(version_id))
    assert MySQLAgentStore().component_version_details(("prompt-v1", "prompt-v2")) == {
        "prompt-v1": ("writing-prompt", "prompt"), "prompt-v2": ("writing-prompt", "prompt"),
    }


def test_list_agents_filters_published_profile_with_wrong_current_version():
    class Store(InMemoryAgentStore):
        def current_published_version(self, agent_id):
            return None

    store = Store()
    store.save_draft(draft(status="published"))
    store.versions["writing-agent"] = [AgentVersion(
        **draft(status="published").model_dump(), version_id="other-v1", version_number=1,
        component_versions={}, published_at="now",
    )]
    assert AgentService(store, AgentRuntime()).list_agents() == []


def test_mysql_current_published_version_rejects_version_owned_by_another_agent(monkeypatch):
    profile = SimpleNamespace(status="published", current_version_id="other-v1")
    wrong = AgentVersion(
        **draft(agent_id="other-agent", status="published").model_dump(), version_id="other-v1",
        version_number=1, component_versions={}, published_at="now",
    )
    monkeypatch.setattr(AGIAgentProfile, "find_one_by", lambda **kwargs: profile)
    store = MySQLAgentStore()
    monkeypatch.setattr(store, "get_version", lambda version_id: wrong)
    assert store.current_published_version("writing-agent") is None
