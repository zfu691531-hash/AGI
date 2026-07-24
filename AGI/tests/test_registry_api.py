import os
from pathlib import Path

os.environ.setdefault("OPENAI_API_KEY", "test")

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.registry_router import get_registry_service, router
from AGI.registry.runtime import RegistryRuntime
from AGI.registry.schemas import RegistrySnapshot
from AGI.registry.service import InMemoryRegistryStore, RegistryService


def client():
    snapshot = RegistrySnapshot(snapshot_id="code-default", components=())
    service = RegistryService(InMemoryRegistryStore(snapshot), RegistryRuntime(snapshot))
    app = FastAPI()
    app.include_router(router, prefix="/agi")
    app.dependency_overrides[get_registry_service] = lambda: service
    return TestClient(app)


def test_draft_test_publish_and_versions_flow():
    api = client()
    draft = {"component_id": "my-prompt", "component_type": "prompt", "origin": "user", "name": "My Prompt", "config": {"content": "Keep it concise", "scope": {"route": "chat"}}}
    assert api.put("/agi/registry/components/my-prompt/draft", json=draft).status_code == 200
    assert api.post("/agi/registry/components/my-prompt/test").json()["data"]["ok"] is True
    recent_runs = api.get("/agi/registry/components/my-prompt/test-runs").json()["data"]
    assert recent_runs[0]["status"] == "passed"
    assert recent_runs[0]["result"]["mode"] == "safe"
    published = api.post("/agi/registry/components/my-prompt/publish")
    assert published.status_code == 200
    assert published.json()["data"]["applied"] is True
    assert len(api.get("/agi/registry/components/my-prompt/versions").json()["data"]) == 1


def test_version_diff_reports_changes_between_immutable_versions():
    api = client()
    draft = {"component_id": "my-prompt", "component_type": "prompt", "origin": "user", "name": "My Prompt", "config": {"content": "first", "scope": {"route": "chat"}}}
    api.put("/agi/registry/components/my-prompt/draft", json=draft)
    api.post("/agi/registry/components/my-prompt/publish")
    draft["config"]["content"] = "second"
    api.put("/agi/registry/components/my-prompt/draft", json=draft)
    api.post("/agi/registry/components/my-prompt/publish")

    response = api.get("/agi/registry/components/my-prompt/diff")

    assert response.status_code == 200
    assert response.json()["data"][0]["from_version"] == 1
    assert response.json()["data"][0]["to_version"] == 2
    assert '-  "content": "first"' in response.json()["data"][0]["diff"]
    assert '+  "content": "second"' in response.json()["data"][0]["diff"]


def test_system_component_cannot_be_edited():
    api = client()
    body = {"component_id": "system", "component_type": "prompt", "origin": "system", "name": "System", "config": {"content": "x"}}
    assert api.put("/agi/registry/components/system/draft", json=body).status_code == 422


def test_system_component_can_be_copied_to_user_draft():
    snapshot = RegistrySnapshot(snapshot_id="code-default", components=())
    service = RegistryService(InMemoryRegistryStore(snapshot), RegistryRuntime(snapshot))
    service.save_draft(__import__('AGI.registry.schemas', fromlist=['RegistryComponentDraft']).RegistryComponentDraft(
        component_id="system-skill", component_type="skill", origin="system", name="System Skill", config={"input_schema": {}, "output_schema": {}, "steps": []},
    ))
    app = FastAPI(); app.include_router(router, prefix="/agi"); app.dependency_overrides[get_registry_service] = lambda: service
    response = TestClient(app).post("/agi/registry/components/system-skill/copy")
    assert response.status_code == 200
    assert response.json()["data"]["origin"] == "user"
    assert response.json()["data"]["component_id"] != "system-skill"


def test_locked_system_prompt_can_be_viewed_tested_and_copied_but_not_edited():
    from AGI.registry.schemas import RegistryComponentDraft
    system_prompt = RegistryComponentDraft(
        component_id="locked-prompt", component_type="prompt", origin="system", name="Locked",
        config={"content": "code-owned", "scope": {"route": "chat"}, "locked": True},
    )
    snapshot = RegistrySnapshot(snapshot_id="code-default", components=(system_prompt,))
    service = RegistryService(InMemoryRegistryStore(snapshot), RegistryRuntime(snapshot))
    app = FastAPI(); app.include_router(router, prefix="/agi"); app.dependency_overrides[get_registry_service] = lambda: service
    api = TestClient(app)

    assert api.get("/agi/registry/components/locked-prompt").json()["data"]["config"]["locked"] is True
    assert api.post("/agi/registry/components/locked-prompt/test").json()["data"]["ok"] is True
    assert api.post("/agi/registry/components/locked-prompt/copy").json()["data"]["origin"] == "user"
    assert api.put("/agi/registry/components/locked-prompt/draft", json=system_prompt.model_dump()).status_code == 422


def test_observability_status_components_cannot_be_copied_as_executable_drafts():
    snapshot = RegistrySnapshot(snapshot_id="code-default", components=(
        __import__('AGI.registry.schemas', fromlist=['RegistryComponentDraft']).RegistryComponentDraft(component_id="trace", component_type="trace", origin="system", name="Trace", config={"asset_ref": "message-metadata"}),
    ))
    service = RegistryService(InMemoryRegistryStore(snapshot), RegistryRuntime(snapshot))
    app = FastAPI(); app.include_router(router, prefix="/agi"); app.dependency_overrides[get_registry_service] = lambda: service
    assert TestClient(app).post("/agi/registry/components/trace/copy").status_code == 404


def test_creates_safe_blank_prompt_and_skill_user_drafts():
    api = client()
    prompt = api.post("/agi/registry/components", json={"component_type": "prompt", "name": "新提示词"})
    skill = api.post("/agi/registry/components", json={"component_type": "skill", "name": "新技能"})
    assert prompt.status_code == 200
    assert prompt.json()["data"]["origin"] == "user"
    assert prompt.json()["data"]["config"] == {"content": "", "scope": {"route": "chat"}}
    assert skill.status_code == 200
    assert skill.json()["data"]["config"]["steps"] == []
    assert prompt.json()["data"]["component_id"] != skill.json()["data"]["component_id"]


def test_rejects_observability_but_allows_supported_mcp_components():
    api = client()
    assert api.post("/agi/registry/components", json={"component_type": "trace", "name": "Trace"}).status_code == 422
    response = api.post("/agi/registry/components", json={"component_type": "mcp", "name": "本地文件"})
    assert response.status_code == 200
    assert response.json()["data"]["config"]["server_definition_id"] == "sophie-local-files"


def test_creates_only_catalogued_tool_and_fixed_stdio_mcp_drafts():
    api = client()
    tool = api.post("/agi/registry/components", json={"component_type": "tool", "name": "天气"})
    mcp = api.post("/agi/registry/components", json={"component_type": "mcp", "name": "本地文件"})

    assert tool.status_code == 200
    assert tool.json()["data"]["config"]["implementation_ref"] == "weather"
    assert mcp.status_code == 200
    assert mcp.json()["data"]["config"]["server_definition_id"] == "sophie-local-files"
    assert "argv" not in mcp.json()["data"]["config"]
    assert "command" not in mcp.json()["data"]["config"]


def test_tool_publish_requires_a_test_of_the_exact_draft():
    api = client()
    created = api.post("/agi/registry/components", json={"component_type": "tool", "name": "天气"}).json()["data"]
    component_id = created["component_id"]

    assert api.post(f"/agi/registry/components/{component_id}/publish").status_code == 409
    assert api.post(f"/agi/registry/components/{component_id}/test").json()["data"]["ok"] is True
    assert api.post(f"/agi/registry/components/{component_id}/publish").status_code == 200

    created["config"]["timeout_ms"] = 12000
    assert api.put(f"/agi/registry/components/{component_id}/draft", json=created).status_code == 200
    assert api.post(f"/agi/registry/components/{component_id}/publish").status_code == 409


def test_mcp_connection_test_does_not_create_a_missing_root(tmp_path):
    api = client()
    created = api.post("/agi/registry/components", json={"component_type": "mcp", "name": "本地文件"}).json()["data"]
    component_id = created["component_id"]
    missing_root = tmp_path / "must-not-be-created"
    created["config"]["root_path"] = str(missing_root)
    assert api.put(f"/agi/registry/components/{component_id}/draft", json=created).status_code == 200

    tested = api.post(f"/agi/registry/components/{component_id}/test").json()["data"]

    assert tested["ok"] is False
    assert tested["errors"][0]["code"] == "mcp_root_not_found"
    assert not Path(missing_root).exists()


def test_default_builtin_ensure_is_read_safe():
    snapshot = RegistrySnapshot(snapshot_id="code-default", components=())
    store = InMemoryRegistryStore(snapshot)
    service = RegistryService(store, RegistryRuntime(snapshot))

    service.ensure_builtin_capabilities()

    assert store.drafts == {}
    assert store.versions == {}
    assert store.test_runs == {}
