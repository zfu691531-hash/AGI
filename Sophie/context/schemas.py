from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ContextKind(str, Enum):
    MEMORY = "memory"
    KNOWLEDGE = "knowledge"
    TOOL_RESULT = "tool_result"


class Sensitivity(str, Enum):
    PUBLIC = "public"
    PRIVATE = "private"


@dataclass(frozen=True)
class ContextItem:
    item_id: str
    kind: ContextKind
    title: str
    content: str
    source: str
    sensitivity: Sensitivity = Sensitivity.PRIVATE
    cloud_allowed: bool = False
    score: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    def trace_dict(self) -> dict[str, Any]:
        """Return metadata safe for runtime traces; never include context content."""
        private = self.sensitivity is Sensitivity.PRIVATE
        return {
            "item_id": self.item_id,
            "kind": self.kind.value,
            "title": "[private]" if private else self.title[:120],
            "source": "[private]" if private else self.source[:160],
            "sensitivity": self.sensitivity.value,
            "cloud_allowed": self.cloud_allowed,
            "score": round(float(self.score), 4),
        }


@dataclass(frozen=True)
class ContextPack:
    items: tuple[ContextItem, ...] = ()
    memory_needed: bool = False
    knowledge_needed: bool = False

    @property
    def requires_local_model(self) -> bool:
        # An intent to recall is not itself private context. Only material that was
        # actually attached can require local execution.
        return any(not item.cloud_allowed for item in self.items)

    @property
    def recalled_memories(self) -> list[dict[str, Any]]:
        return [
            {
                "memory_uuid": item.item_id,
                "memory_type": item.metadata.get("memory_type", "memory"),
                "title": item.title,
                "content": item.content,
                "source_id": item.metadata.get("source_id"),
            }
            for item in self.items
            if item.kind is ContextKind.MEMORY
        ]

    def trace_dict(self) -> dict[str, Any]:
        counts = {kind.value: 0 for kind in ContextKind}
        for item in self.items:
            counts[item.kind.value] += 1
        return {
            "version": "baseline-v1",
            "memory_needed": self.memory_needed,
            "knowledge_needed": self.knowledge_needed,
            "requires_local_model": self.requires_local_model,
            "counts": counts,
            "items": [item.trace_dict() for item in self.items],
        }
