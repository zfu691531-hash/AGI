from dataclasses import dataclass
from datetime import datetime

from memory_platform.domain.models import utc_now


@dataclass(frozen=True)
class DomainEvent:
    event_id: str
    occurred_at: datetime
    trace_id: str | None = None


@dataclass(frozen=True)
class MemoryAtomExtracted(DomainEvent):
    atom_id: str = ""


@dataclass(frozen=True)
class MemoryNodeCreated(DomainEvent):
    node_id: str = ""


@dataclass(frozen=True)
class MemoryNodeMerged(DomainEvent):
    node_id: str = ""


@dataclass(frozen=True)
class MemoryContradicted(DomainEvent):
    node_id: str = ""


def event_now(event_id: str, trace_id: str | None = None) -> DomainEvent:
    return DomainEvent(event_id=event_id, occurred_at=utc_now(), trace_id=trace_id)
