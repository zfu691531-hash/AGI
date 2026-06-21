from memory_platform.domain.enums import MemoryLayer, MemoryModality, coerce_memory_layer
from memory_platform.domain.models import MemoryAtom, RecallItem, RecallPolicy
from memory_platform.plugins.base import BaseScenarioPlugin


class EducationPlugin(BaseScenarioPlugin):
    def __init__(self) -> None:
        super().__init__(scene="education", display_name="Education")

    def entity_keywords(self) -> dict[str, str]:
        return {
            "数学": "subject",
            "二次函数": "knowledge_point",
            "函数": "knowledge_point",
            "几何": "knowledge_point",
            "错题": "learning_event",
            "考试": "learning_event",
            "作业": "learning_event",
            "知识点": "knowledge_point",
            "不适合": "ability_signal",
            "学不会": "ability_signal",
            "复盘": "strategy",
        }

    def classify_layer(self, atom: MemoryAtom) -> MemoryLayer:
        explicit = atom.metadata.get("layer")
        if explicit:
            try:
                return coerce_memory_layer(str(explicit))
            except ValueError:
                pass
        text = atom.content
        if any(tag in atom.psychological_tags for tag in {"self_doubt", "anxiety"}):
            return MemoryLayer.OPINION
        if "复盘" in text or "提醒" in text or MemoryModality.ACTION_INTENT in atom.modalities:
            return MemoryLayer.PREDICTION
        if any(word in text for word in ("总是", "经常", "容易")):
            return MemoryLayer.GENERALIZATION
        if any(word in text for word in ("错题", "考试", "作业", "知识点", "二次函数", "几何")):
            return MemoryLayer.FACT
        return super().classify_layer(atom)

    def normalized_key(self, atom: MemoryAtom, layer: MemoryLayer, default_key: str) -> str:
        if atom.metadata.get("category") == "learning_document_chunk" and atom.metadata.get("chunk_id"):
            document_id = str(atom.metadata.get("document_id") or "unknown_document")
            chunk_id = str(atom.metadata["chunk_id"])
            return f"edu:knowledge:{document_id}:{chunk_id}"
        return default_key

    def default_recall_policy(self, query: str, context: dict, mode: str = "auto") -> RecallPolicy:
        policy = super().default_recall_policy(query, context, mode)
        policy.bucket_budgets = {"F": 4, "E": 2, "G": 2, "O": 3, "S": 2, "P": 2}
        policy.include_layers = [
            MemoryLayer.FACT,
            MemoryLayer.EXPERIENCE,
            MemoryLayer.GENERALIZATION,
            MemoryLayer.OPINION,
            MemoryLayer.STATE,
            MemoryLayer.PREDICTION,
        ]
        return policy

    def format_context(self, items: list[RecallItem], recent_messages: list[dict], mode: str) -> str:
        lines = [f"【记忆模式】{mode}"]
        learning = [item for item in items if item.layer in {MemoryLayer.FACT, MemoryLayer.GENERALIZATION}]
        feelings = [item for item in items if item.layer == MemoryLayer.OPINION]
        actions = [item for item in items if item.layer == MemoryLayer.PREDICTION]
        if learning:
            lines.append("【学习事实】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in learning[:5])
        if feelings:
            lines.append("【情绪与观点】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in feelings[:4])
        if actions:
            lines.append("【近期意图】")
            lines.extend(f"- {item.content}（可信度 {item.confidence:.2f}）" for item in actions[:3])
        if recent_messages:
            lines.append("【最近对话】")
            lines.extend(f"- {msg['role']}: {msg['content']}" for msg in recent_messages[-4:])
        if len(lines) == 1:
            lines.append("【召回】暂无可用记忆")
        return "\n".join(lines)
