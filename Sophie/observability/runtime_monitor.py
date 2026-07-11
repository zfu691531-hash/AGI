import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


SENSITIVE_MARKERS = ("password", "passwd", "secret", "token", "api_key", "authorization", "cookie")


class SophieRuntimeMonitor:
    def __init__(self, log_path: Path | None = None, voice_state_path: Path | None = None):
        root = Path(__file__).resolve().parents[2]
        self.log_path = log_path or root / "logs" / "sophie-runtime.jsonl"
        self.voice_state_path = voice_state_path or root / "logs" / "sophie-voice-state.json"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(
        self,
        component: str,
        event: str,
        *,
        status: str = "info",
        duration_ms: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        item = {
            "event_id": uuid.uuid4().hex,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "component": component,
            "event": event,
            "status": status,
            "duration_ms": duration_ms,
            "details": self._sanitize(details or {}),
        }
        encoded = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            with self.log_path.open("a", encoding="utf-8") as stream:
                stream.write(encoded + "\n")
        return item

    def list_events(self, limit: int = 50) -> list[dict[str, Any]]:
        limit = min(max(int(limit), 1), 200)
        if not self.log_path.exists():
            return []
        with self._lock:
            lines = self.log_path.read_text(encoding="utf-8").splitlines()[-limit:]
        events = []
        for line in reversed(lines):
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return events

    def set_voice_listener(self, *, active: bool, pid: int | None = None) -> None:
        state = {
            "active": bool(active),
            "pid": int(pid) if active and pid else None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            self.voice_state_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        self.record(
            "voice",
            "listener.started" if active else "listener.stopped",
            status="success",
            details={"microphone_active": bool(active)},
        )

    def status(self, process_checker: Callable[[int], bool] | None = None) -> dict[str, Any]:
        voice = self._read_voice_state()
        checker = process_checker or self._process_exists
        active = bool(voice.get("active") and voice.get("pid") and checker(int(voice["pid"])))
        return {
            "backend": {"active": True},
            "runtime_log": {
                "active": True,
                "path": str(self.log_path),
                "event_count": self._event_count(),
            },
            "voice_listener": {
                "active": active,
                "microphone_active": active,
                "pid": voice.get("pid") if active else None,
                "updated_at": voice.get("updated_at"),
            },
        }

    def _read_voice_state(self) -> dict[str, Any]:
        if not self.voice_state_path.exists():
            return {"active": False, "pid": None, "updated_at": None}
        try:
            return json.loads(self.voice_state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"active": False, "pid": None, "updated_at": None}

    def _event_count(self) -> int:
        if not self.log_path.exists():
            return 0
        with self._lock:
            with self.log_path.open("r", encoding="utf-8") as stream:
                return sum(1 for _ in stream)

    @classmethod
    def _sanitize(cls, value: Any, key: str = "") -> Any:
        normalized = key.lower()
        if any(marker in normalized for marker in SENSITIVE_MARKERS):
            return "[REDACTED]"
        if isinstance(value, dict):
            return {str(item_key): cls._sanitize(item_value, str(item_key)) for item_key, item_value in value.items()}
        if isinstance(value, (list, tuple)):
            return [cls._sanitize(item) for item in value]
        if isinstance(value, str):
            return value[:500]
        if value is None or isinstance(value, (bool, int, float)):
            return value
        return str(value)[:500]

    @staticmethod
    def _process_exists(pid: int) -> bool:
        try:
            os.kill(pid, 0)
            return True
        except (OSError, ValueError):
            return False


runtime_monitor = SophieRuntimeMonitor()
