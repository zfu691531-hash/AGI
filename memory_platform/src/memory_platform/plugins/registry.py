from memory_platform.plugins.base import BaseScenarioPlugin
from memory_platform.plugins.ecommerce import ECommercePlugin
from memory_platform.plugins.education import EducationPlugin
from memory_platform.plugins.elder_care import ElderCarePlugin
from memory_platform.plugins.generic_assistant import GenericAssistantPlugin


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, BaseScenarioPlugin] = {}

    def register(self, plugin: BaseScenarioPlugin) -> None:
        self._plugins[plugin.scene] = plugin

    def get(self, scene: str) -> BaseScenarioPlugin:
        return self._plugins.get(scene) or self._plugins["generic_assistant"]

    def list_scenes(self) -> list[dict[str, str]]:
        return [
            {"scene": plugin.scene, "display_name": plugin.display_name}
            for plugin in self._plugins.values()
        ]


def build_default_registry() -> PluginRegistry:
    registry = PluginRegistry()
    registry.register(GenericAssistantPlugin())
    registry.register(ECommercePlugin())
    registry.register(EducationPlugin())
    registry.register(ElderCarePlugin())
    return registry
