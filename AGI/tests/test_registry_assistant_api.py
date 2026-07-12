import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.registry.assistant import RegistryAssistantService, RegistryPageContext
from AGI.registry.runtime import RegistryRuntime
from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.registry.service import InMemoryRegistryStore, RegistryService


class Provider:
    def __init__(self, payload):
        self.payload = payload

    def chat(self, messages, **kwargs):
        return json.dumps(self.payload, ensure_ascii=False)


def registry_service():
    snapshot = RegistrySnapshot(snapshot_id="s1", components=())
    service = RegistryService(InMemoryRegistryStore(snapshot), RegistryRuntime(snapshot))
    service.save_draft(RegistryComponentDraft(component_id="mine", component_type="prompt", origin="user", name="Mine", config={"content": "old", "scope": {"route": "chat"}}))
    return service


def test_assistant_updates_only_the_current_validated_draft():
    service = registry_service()
    assistant = RegistryAssistantService(service, Provider({"reply": "已调整", "name": "Mine", "config": {"content": "new", "scope": {"route": "chat"}}}))
    result = assistant.apply("改得更自然", RegistryPageContext(route="/agent/components/prompt/mine", component_type="prompt", component_id="mine"))
    assert result.component.config["content"] == "new"
    assert service.get_draft("mine").config["content"] == "new"
    assert result.summary == "已调整"


def test_assistant_rejects_secret_fields_and_cross_component_context():
    service = registry_service()
    secret = RegistryAssistantService(service, Provider({"reply": "x", "name": "Mine", "config": {"content": "x", "api_token": "forbidden"}}))
    with pytest.raises(ValueError, match="secret_field_forbidden"):
        secret.apply("改", RegistryPageContext(route="/agent/components/prompt/mine", component_type="prompt", component_id="mine"))
    with pytest.raises(ValueError, match="component_context_mismatch"):
        secret.apply("改", RegistryPageContext(route="/agent/components/prompt/other", component_type="prompt", component_id="other"))


def test_assistant_can_create_a_prompt_draft_but_has_no_publish_operation():
    service = registry_service()
    assistant = RegistryAssistantService(service, Provider({"reply": "已创建", "name": "旅行助手", "config": {"content": "规划旅行"}}))
    result = assistant.apply("创建旅行 Prompt", RegistryPageContext(route="/agent/components/prompt", component_type="prompt"))
    assert result.component.origin == "user"
    assert result.component.config["content"] == "规划旅行"
    assert result.component.config["scope"] == {"route": "chat"}
    assert not hasattr(assistant, "publish")


def test_assistant_http_api_returns_the_validated_saved_draft():
    from AGI.api.registry_assistant_router import get_registry_assistant, router
    service = registry_service()
    assistant = RegistryAssistantService(service, Provider({"reply": "已修改", "name": "Mine", "config": {"content": "api", "scope": {"route": "chat"}}}))
    app = FastAPI(); app.include_router(router, prefix="/agi"); app.dependency_overrides[get_registry_assistant] = lambda: assistant
    response = TestClient(app).post("/agi/registry/assistant/draft", json={"message": "修改", "page_context": {"route": "/agent/components/prompt/mine", "component_type": "prompt", "component_id": "mine"}})
    assert response.status_code == 200
    assert response.json()["data"]["component"]["config"]["content"] == "api"


def test_assistant_explains_non_editable_pages_without_creating_a_draft():
    service = registry_service()
    assistant = RegistryAssistantService(service, Provider({"reply": "这是模型状态页", "name": "", "config": {}}))
    result = assistant.apply("这是什么", RegistryPageContext(route="/agent/components/model", component_type="model"))
    assert result.component is None
    assert result.reply == "这是模型状态页"


def test_assistant_refuses_secret_bearing_user_input_before_model_call():
    service = registry_service()
    assistant = RegistryAssistantService(service, Provider({"reply": "x", "name": "Mine", "config": {}}))
    with pytest.raises(ValueError, match="secret_input_forbidden"):
        assistant.apply("把 api_token=real-secret 写进去", RegistryPageContext(route="/agent/components/prompt/mine", component_type="prompt", component_id="mine"))


def test_assistant_can_create_a_prompt_from_the_model_page():
    service = registry_service()
    assistant = RegistryAssistantService(service, Provider({"reply": "已创建写作提示词", "name": "写作", "config": {"prompt": "认真写作"}}))
    result = assistant.apply("我想创建一个写作提示词", RegistryPageContext(route="/agent/components/model", component_type="model"))
    assert result.component.component_type == "prompt"
    assert result.component.name == "写作"
    assert result.component.config == {"content": "认真写作", "scope": {"route": "chat"}}
