from AGI.registry.runtime import build_code_default_snapshot
from AGI.registry.service import InMemoryRegistryStore, RegistryService
from AGI.services.desktop_skill_learning import DesktopSkillLearningService


class NoopRuntime:
    def load(self, _snapshot):
        return None


def test_successful_multi_action_trajectory_becomes_review_only_sanitized_draft():
    snapshot = build_code_default_snapshot()
    store = InMemoryRegistryStore(snapshot)
    service = RegistryService(store, NoopRuntime())
    learning = DesktopSkillLearningService(service_factory=lambda: service)

    learned = learning.observe(
        "在新应用里搜索测试内容",
        [
            {"desktop_action": "launch_app", "bundle_id": "com.example.app"},
            {"desktop_action": "capture", "app": "Example"},
            {"desktop_action": "type_text", "text": "不应保存的原文"},
            {"desktop_action": "press_key", "keys": ["return"]},
        ],
        snapshot,
    )

    assert learned is not None
    assert learned["status"] == "draft_created"
    draft = service.get_draft(str(learned["component_id"]))
    assert draft is not None
    assert draft.config["implementation_ref"] == "desktop_guided"
    assert draft.config["review_required"] is True
    assert "不应保存的原文" not in draft.model_dump_json()
    assert [step["action"] for step in draft.config["trajectory"]] == [
        "launch_app",
        "capture",
        "type_text",
        "press_key",
    ]


def test_single_action_and_sensitive_requests_are_not_learned():
    snapshot = build_code_default_snapshot()
    store = InMemoryRegistryStore(snapshot)
    service = RegistryService(store, NoopRuntime())
    learning = DesktopSkillLearningService(service_factory=lambda: service)

    assert learning.observe(
        "打开应用",
        [{"desktop_action": "launch_app", "bundle_id": "com.example.app"}],
        snapshot,
    ) is None
    assert learning.observe(
        "输入密码 password=secret",
        [{"desktop_action": "click"}, {"desktop_action": "type_text"}],
        snapshot,
    ) is None
