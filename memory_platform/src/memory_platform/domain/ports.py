from __future__ import annotations

from typing import Protocol

from memory_platform.domain.models import MemoryAtom, MemoryNode, RawMemoryEvent


class MemoryRepository(Protocol):
    def save_raw_event(self, event: RawMemoryEvent) -> None: ...

    def raw_event_exists(self, tenant_id: str, user_id: str, source_event_id: str) -> bool: ...

    def save_atom(self, atom: MemoryAtom, node_id: str) -> None: ...

    def find_node_by_key(
        self, tenant_id: str, user_id: str, scene: str, layer: str, normalized_key: str
    ) -> MemoryNode | None: ...

    def save_node(self, node: MemoryNode) -> None: ...

    def get_node(self, node_id: str) -> MemoryNode | None: ...


class VectorIndexPort(Protocol):
    def upsert(self, node: MemoryNode) -> None: ...

    def search(self, query: str, candidates: list[MemoryNode], limit: int) -> list[tuple[str, float]]: ...


class MemoryExtractorPort(Protocol):
    def extract(self, event: RawMemoryEvent, plugin: object) -> list[MemoryAtom]: ...
