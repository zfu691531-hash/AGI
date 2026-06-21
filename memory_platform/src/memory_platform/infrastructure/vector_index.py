from __future__ import annotations

from memory_platform.domain.models import MemoryNode
from memory_platform.domain.policies import RecallScorer


class SimpleVectorIndex:
    """A deterministic local fallback for semantic recall adapters."""

    def __init__(self) -> None:
        self._nodes: dict[str, MemoryNode] = {}
        self._scorer = RecallScorer()

    def upsert(self, node: MemoryNode) -> None:
        self._nodes[node.node_id] = node

    def rebuild(self, nodes: list[MemoryNode]) -> None:
        self._nodes = {node.node_id: node for node in nodes}

    def search(self, query: str, candidates: list[MemoryNode], limit: int = 10) -> list[tuple[str, float]]:
        if not candidates:
            candidates = list(self._nodes.values())
        scored = []
        for node in candidates:
            text = f"{node.title}\n{node.content}\n{node.summary or ''}"
            score = self._scorer.lexical_score(query, text)
            if score > 0:
                scored.append((node.node_id, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit]
