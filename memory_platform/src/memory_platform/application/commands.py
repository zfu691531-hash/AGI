from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from memory_platform.domain.enums import SourceType


@dataclass(frozen=True)
class ExtractMemoryCommand:
    tenant_id: str
    user_id: str
    scene: str
    source_type: SourceType
    source_event_id: str
    content: str
    occurred_at: datetime | None
    metadata: dict[str, Any]
    trace_id: str
    write: bool = True


@dataclass(frozen=True)
class RecordFeedbackCommand:
    tenant_id: str
    user_id: str
    scene: str
    target_id: str
    accepted: bool | None
    score: float | None
    comment: str | None
    metadata: dict[str, Any] = field(default_factory=dict)
    trace_id: str = ""


@dataclass(frozen=True)
class ReflectMemoryCommand:
    tenant_id: str
    user_id: str
    scene: str
    time_window_days: int = 30
    write: bool = False
    trace_id: str = ""


@dataclass(frozen=True)
class MemoryLifecycleCommand:
    memory_id: str
    action: str
    operator_id: str
    comment: str = ""
    content: str | None = None
    evidence_content: str | None = None
    evidence_refs: list[str] = field(default_factory=list)
    confidence: float | None = None
    confidence_delta: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    trace_id: str = ""
