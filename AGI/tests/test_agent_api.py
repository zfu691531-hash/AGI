import os

os.environ.setdefault("OPENAI_API_KEY", "test")

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.agents.runtime import AgentRuntime
from AGI.agents.service import AgentService, InMemoryAgentStore
from AGI.api.dependencies import get_sophie_local_user_id


def client(component_versions=None):
    from AGI.api.agent_router import get_agent_service, router

    service = AgentService(InMemoryAgentStore(component_versions=component_versions), AgentRuntime())
    app = FastAPI()
    app.include_router(router, prefix="/agi")
    app.dependency_overrides[get_sophie_local_user_id] = lambda: "sophie-local-user"
    app.dependency_overrides[get_agent_service] = lambda: service
    return TestClient(app)


def test_agent_api_create_edit_test_publish():
    api = client({"prompt-v1": "prompt"})
    created = api.post("/agi/agents", json={"name": "写作助手"})
    assert created.status_code == 200
    agent = created.json()["data"]
    agent["personality"]["instructions"] = "清晰写作"
    agent["prompt_version_ids"] = ["prompt-v1"]
    agent["test_cases"] = ["写摘要"]
    assert api.put(f"/agi/agents/{agent['agent_id']}/draft", json=agent).status_code == 200
    assert api.post(f"/agi/agents/{agent['agent_id']}/test").json()["data"]["ok"] is True
    published = api.post(f"/agi/agents/{agent['agent_id']}/publish")
    assert published.status_code == 200
    assert published.json()["data"]["version"]["version_number"] == 1

    assert api.get("/agi/agents").json()["data"][0]["agent_id"] == agent["agent_id"]
    assert api.get(f"/agi/agents/{agent['agent_id']}").json()["data"]["name"] == "写作助手"
    versions = api.get(f"/agi/agents/{agent['agent_id']}/versions").json()["data"]
    assert len(versions) == 1

    rollback = api.post(f"/agi/agents/{agent['agent_id']}/rollback/{versions[0]['version_id']}")
    assert rollback.status_code == 200
    assert rollback.json()["data"]["version"]["version_number"] == 2


def test_agent_api_maps_unknown_agents_to_404():
    api = client()
    assert api.get("/agi/agents/missing-agent").status_code == 404
    assert api.put("/agi/agents/missing-agent/draft", json={
        "agent_id": "missing-agent", "name": "Missing",
        "personality": {"instructions": "help"}, "test_cases": ["test"],
    }).status_code == 404
    assert api.post("/agi/agents/missing-agent/test").status_code == 404
    assert api.post("/agi/agents/missing-agent/publish").status_code == 404
    assert api.get("/agi/agents/missing-agent/versions").status_code == 404
    assert api.post("/agi/agents/missing-agent/rollback/version-1").status_code == 404


def test_agent_api_rejects_mismatched_ids_and_invalid_component_references():
    api = client({"prompt-v1": "prompt", "skill-v1": "skill"})
    agent = api.post("/agi/agents", json={"name": "助手"}).json()["data"]

    mismatched = dict(agent, agent_id="another-agent")
    assert api.put(f"/agi/agents/{agent['agent_id']}/draft", json=mismatched).status_code == 422

    missing = dict(agent, prompt_version_ids=["missing-prompt"])
    assert api.put(f"/agi/agents/{agent['agent_id']}/draft", json=missing).status_code == 422

    wrong_type = dict(agent, prompt_version_ids=["skill-v1"])
    assert api.put(f"/agi/agents/{agent['agent_id']}/draft", json=wrong_type).status_code == 422


def test_agent_api_maps_publish_and_rollback_failures_to_409():
    api = client()
    agent = api.post("/agi/agents", json={"name": "助手"}).json()["data"]
    agent_id = agent["agent_id"]

    publish = api.post(f"/agi/agents/{agent_id}/publish")
    assert publish.status_code == 409
    assert publish.json()["detail"] == "agent_test_required"

    rollback = api.post(f"/agi/agents/{agent_id}/rollback/missing-version")
    assert rollback.status_code == 409
    assert rollback.json()["detail"] == "version_not_found"


def test_agent_router_is_registered_under_main_agi_router():
    from AGI.api.router import router

    paths = {route.path for route in router.routes}
    assert "/agi/agents" in paths
