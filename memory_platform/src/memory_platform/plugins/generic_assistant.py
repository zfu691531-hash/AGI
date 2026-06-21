from memory_platform.domain.enums import MemoryLayer
from memory_platform.domain.models import RecallPolicy
from memory_platform.plugins.base import BaseScenarioPlugin


class GenericAssistantPlugin(BaseScenarioPlugin):
    def __init__(self) -> None:
        super().__init__(scene="generic_assistant", display_name="Generic Assistant")

    def entity_keywords(self) -> dict[str, str]:
        return {
            "提醒": "task",
            "待办": "task",
            "偏好": "preference",
            "目标": "goal",
            "计划": "plan",
            "家人": "person",
            "朋友": "person",
        }

    def default_recall_policy(self, query: str, context: dict, mode: str = "auto") -> RecallPolicy:
        policy = super().default_recall_policy(query, context, mode)
        policy.bucket_budgets = {"F": 3, "O": 3, "S": 2, "P": 3, "E": 2}
        policy.include_layers = [
            MemoryLayer.FACT,
            MemoryLayer.OPINION,
            MemoryLayer.STATE,
            MemoryLayer.PREDICTION,
            MemoryLayer.EXPERIENCE,
        ]
        return policy
