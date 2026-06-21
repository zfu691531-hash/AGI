from __future__ import annotations

from dataclasses import dataclass

from memory_platform.domain.enums import LogicalPolarity, MemoryLayer, MemoryModality, coerce_memory_layer
from memory_platform.domain.models import EntityMention, MemoryAtom, RecallItem, RecallPolicy


@dataclass
class BaseScenarioPlugin:
    scene: str
    display_name: str

    def classify_layer(self, atom: MemoryAtom) -> MemoryLayer:
        explicit = atom.metadata.get("layer")
        if explicit:
            try:
                return coerce_memory_layer(str(explicit))
            except ValueError:
                pass
        if MemoryModality.ACTION_INTENT in atom.modalities:
            return MemoryLayer.PREDICTION
        if MemoryModality.SUBJECTIVE_OPINION in atom.modalities:
            return MemoryLayer.OPINION
        if MemoryModality.AGENT_EXPERIENCE in atom.modalities:
            return MemoryLayer.EXPERIENCE
        if MemoryModality.OBSERVATION in atom.modalities:
            return MemoryLayer.GENERALIZATION
        return MemoryLayer.FACT

    def classification_version(self) -> str:
        return "memory-unit-rule-baseline-v1"

    def default_subject_type(self) -> str:
        return "user"

    def subject_type(self, atom: MemoryAtom) -> str:
        return str(atom.metadata.get("subject_type") or self.default_subject_type())

    def subject_id(self, atom: MemoryAtom) -> str:
        explicit = atom.metadata.get("subject_id")
        if explicit:
            return str(explicit)
        if ":" in atom.user_id:
            return atom.user_id.split(":", 1)[1]
        return atom.user_id

    def memory_scope(self, atom: MemoryAtom, layer: MemoryLayer) -> str:
        explicit = atom.metadata.get("scope")
        if explicit:
            return str(explicit)
        function = self.memory_function(atom, layer)
        if function == "working":
            return "working"
        if self.subject_type(atom) == "shared":
            return "shared_platform"
        return "private"

    def memory_function(self, atom: MemoryAtom, layer: MemoryLayer) -> str:
        explicit = atom.metadata.get("function") or atom.metadata.get("memory_function")
        if explicit:
            return str(explicit)
        if layer == MemoryLayer.FACT or layer == MemoryLayer.STATE:
            return "fact"
        if layer == MemoryLayer.OPINION:
            return "preference"
        if layer == MemoryLayer.EXPERIENCE:
            return "experience"
        if layer == MemoryLayer.GENERALIZATION:
            return "strategy" if MemoryModality.AGENT_EXPERIENCE in atom.modalities else "preference"
        if layer == MemoryLayer.PREDICTION:
            return "working"
        return "fact"

    def normalized_key(self, atom: MemoryAtom, layer: MemoryLayer, default_key: str) -> str:
        return default_key

    def default_recall_policy(self, query: str, context: dict, mode: str = "auto") -> RecallPolicy:
        return RecallPolicy(
            scene=self.scene,
            mode=mode,
            token_budget=1800,
            bucket_budgets={"F": 3, "E": 2, "G": 2, "O": 2, "S": 2, "P": 1},
            min_confidence=0.2,
            include_layers=[
                MemoryLayer.FACT,
                MemoryLayer.EXPERIENCE,
                MemoryLayer.GENERALIZATION,
                MemoryLayer.OPINION,
                MemoryLayer.STATE,
                MemoryLayer.PREDICTION,
            ],
        )

    def safety_keywords(self) -> list[str]:
        return []

    def entity_keywords(self) -> dict[str, str]:
        return {}

    def extra_modalities(self, text: str) -> list[MemoryModality]:
        return []

    def normalize_modalities(self, text: str, modalities: list[MemoryModality]) -> list[MemoryModality]:
        return modalities

    def adjust_polarity(self, text: str, polarity: LogicalPolarity) -> LogicalPolarity:
        return polarity

    def extra_entities(self, text: str) -> list[EntityMention]:
        return []

    def extra_tags(self, text: str) -> list[str]:
        return []

    def format_context(self, items: list[RecallItem], recent_messages: list[dict], mode: str) -> str:
        lines = [f"[mode] {mode}"]
        if recent_messages:
            lines.append("[recent]")
            for message in recent_messages[-6:]:
                lines.append(f"- {message['role']}: {message['content']}")
        if items:
            lines.append("[memory]")
            for item in items:
                lines.append(
                    f"- ({item.layer.value}, confidence={item.confidence:.2f}) {item.content}"
                )
        else:
            lines.append("[memory] No reliable memory has been recalled yet.")
        return "\n".join(lines)
