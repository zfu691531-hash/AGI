from memory_platform.domain.enums import MemoryLayer, MemoryModality
from memory_platform.domain.models import MemoryAtom, RecallItem, RecallPolicy
from memory_platform.plugins.base import BaseScenarioPlugin


class ElderCarePlugin(BaseScenarioPlugin):
    def __init__(self) -> None:
        super().__init__(scene="elder_care", display_name="Elder Care")

    def entity_keywords(self) -> dict[str, str]:
        return {
            "过敏": "safety_fact",
            "用药": "medication",
            "药": "medication",
            "跌倒": "risk",
            "血压": "health_metric",
            "紧急联系人": "emergency_contact",
            "医院": "care_place",
            "家属": "person",
        }

    def safety_keywords(self) -> list[str]:
        return ["过敏", "跌倒", "用药", "紧急联系人", "胸痛", "呼吸", "血压", "昏倒"]

    def classify_layer(self, atom: MemoryAtom) -> MemoryLayer:
        if any(keyword in atom.content for keyword in self.safety_keywords()):
            return MemoryLayer.STATE
        if MemoryModality.ACTION_INTENT in atom.modalities:
            return MemoryLayer.PREDICTION
        return super().classify_layer(atom)

    def default_recall_policy(self, query: str, context: dict, mode: str = "auto") -> RecallPolicy:
        policy = super().default_recall_policy(query, context, mode)
        policy.bucket_budgets = {"S": 5, "F": 4, "P": 2, "E": 1}
        policy.include_layers = [
            MemoryLayer.STATE,
            MemoryLayer.FACT,
            MemoryLayer.PREDICTION,
            MemoryLayer.EXPERIENCE,
        ]
        policy.safety_first = True
        return policy

    def format_context(self, items: list[RecallItem], recent_messages: list[dict], mode: str) -> str:
        safety = [item for item in items if any(word in item.content for word in self.safety_keywords())]
        lines = [f"【记忆模式】{mode}"]
        if safety:
            lines.append("【安全最小集】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in safety[:5])
        other = [item for item in items if item not in safety]
        if other and mode != "interrupt":
            lines.append("【照护上下文】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in other[:4])
        if len(lines) == 1:
            lines.append("【召回】暂无可用安全记忆")
        return "\n".join(lines)
