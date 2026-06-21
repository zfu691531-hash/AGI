from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RecallMemoryQuery:
    tenant_id: str
    user_id: str
    scene: str
    query: str
    trace_id: str = ""
    context: dict[str, Any] = field(default_factory=dict)
    token_budget: int = 1800
    mode: str = "auto"
    min_confidence: float = 0.2
    time_window_days: int | None = None


@dataclass(frozen=True)
class ChatQuery:
    tenant_id: str
    user_id: str
    scene: str
    session_id: str
    message: str
    context: dict[str, Any] = field(default_factory=dict)
    mode: str = "auto"
    trace_id: str = ""
