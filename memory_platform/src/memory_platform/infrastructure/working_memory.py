from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from uuid import uuid4


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class WorkingMemoryEntry:
    entry_id: str
    tenant_id: str
    user_id: str
    scene: str
    content: str
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=utc_now)
    expires_at: datetime = field(default_factory=utc_now)


class InMemoryWorkingMemoryStore:
    def __init__(self) -> None:
        self._entries: dict[str, WorkingMemoryEntry] = {}

    def put(
        self,
        *,
        tenant_id: str,
        user_id: str,
        scene: str,
        content: str,
        metadata: dict | None = None,
        ttl_seconds: int = 600,
    ) -> WorkingMemoryEntry:
        self._purge_expired()
        entry = WorkingMemoryEntry(
            entry_id=f"working_{uuid4().hex[:12]}",
            tenant_id=tenant_id,
            user_id=user_id,
            scene=scene,
            content=content,
            metadata=metadata or {},
            expires_at=utc_now() + timedelta(seconds=max(1, ttl_seconds)),
        )
        self._entries[entry.entry_id] = entry
        return entry

    def list(self, *, tenant_id: str, user_id: str, scene: str, limit: int = 5) -> list[WorkingMemoryEntry]:
        self._purge_expired()
        entries = [
            entry
            for entry in self._entries.values()
            if entry.tenant_id == tenant_id and entry.user_id == user_id and entry.scene == scene
        ]
        entries.sort(key=lambda entry: entry.created_at, reverse=True)
        return entries[:limit]

    def get(self, entry_id: str) -> WorkingMemoryEntry | None:
        self._purge_expired()
        return self._entries.get(entry_id)

    def delete(self, entry_id: str) -> bool:
        self._purge_expired()
        return self._entries.pop(entry_id, None) is not None

    def _purge_expired(self) -> None:
        now = utc_now()
        expired = [entry_id for entry_id, entry in self._entries.items() if entry.expires_at <= now]
        for entry_id in expired:
            self._entries.pop(entry_id, None)
