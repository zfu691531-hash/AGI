from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from threading import RLock

from commerce_agent_cluster.domain.models import TraceRecord


class TraceNotFoundError(KeyError):
    pass


class TraceRepository:
    """SQLite-backed trace store.

    Trace is an observability read model, not the business source of truth.
    Legacy JSON stores are imported once when a matching SQLite DB is empty.
    """

    def __init__(self, path: str | os.PathLike[str] | None = None, *, max_items: int = 500) -> None:
        self.max_items = max_items
        raw_path = path if path is not None else os.getenv("COMMERCE_TRACE_STORE_PATH", ".commerce_state/traces.sqlite")
        self.legacy_json_path: Path | None = None
        self.path = self._sqlite_path(raw_path)
        self._lock = RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_db()
        self._load_legacy_json_if_needed(raw_path)

    def save(self, trace: TraceRecord) -> None:
        payload = json.dumps(trace.model_dump(mode="json"), ensure_ascii=False)
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO trace_records (
                    trace_id, task_id, tenant_id, subject_id, task_type,
                    status, risk_level, created_at, updated_at, payload_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(trace_id) DO UPDATE SET
                    task_id = excluded.task_id,
                    tenant_id = excluded.tenant_id,
                    subject_id = excluded.subject_id,
                    task_type = excluded.task_type,
                    status = excluded.status,
                    risk_level = excluded.risk_level,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at,
                    payload_json = excluded.payload_json
                """,
                (
                    trace.trace_id,
                    trace.task.task_id,
                    trace.task.tenant_id,
                    trace.task.subject_id,
                    trace.task.task_type,
                    trace.task.status,
                    trace.task.risk_level,
                    trace.created_at.isoformat(),
                    trace.updated_at.isoformat(),
                    payload,
                ),
            )
            self._save_step_projection_locked(trace)
            self._trim_locked()

    def get(self, trace_id: str) -> TraceRecord:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM trace_records WHERE trace_id = ?",
                (trace_id,),
            ).fetchone()
        if row is None:
            raise TraceNotFoundError(trace_id)
        return self._row_to_trace(row)

    def list(self, limit: int = 100) -> list[TraceRecord]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT payload_json
                FROM trace_records
                ORDER BY updated_at DESC, rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [trace for row in rows if (trace := self._safe_row_to_trace(row)) is not None]

    def find_by_task_id(self, task_id: str) -> TraceRecord:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json FROM trace_records WHERE task_id = ? ORDER BY updated_at DESC LIMIT 1",
                (task_id,),
            ).fetchone()
        if row is None:
            raise TraceNotFoundError(task_id)
        return self._row_to_trace(row)

    def dead_letters(self) -> list[dict]:
        items: list[dict] = []
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT *
                FROM trace_steps
                WHERE status = 'failed'
                ORDER BY ended_at DESC, rowid DESC
                LIMIT ?
                """,
                (self.max_items,),
            ).fetchall()
        for row in rows:
            result = self._loads(row["result_json"], {})
            items.append(
                {
                    "dead_letter_id": f"dlq_{row['step_id']}",
                    "original_message_id": row["step_id"],
                    "trace_id": row["trace_id"],
                    "task_id": row["task_id"],
                    "failed_at": row["ended_at"],
                    "retry_count": row["retry_count"],
                    "error_code": row["error_code"],
                    "error_message": result.get("error"),
                    "payload_snapshot": self._loads(row["input_json"], {}),
                    "replayable": row["step_type"] not in {"payment", "refund"},
                    "compensatable": row["step_type"] in {"feedback", "memory_recall", "tool_call"},
                }
            )
        return items

    def list_step_rows(self, limit: int = 1000) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT trace_id, task_id, step_id, step_type, owner_agent, status,
                       retry_count, error_code, latency_ms
                FROM trace_steps
                ORDER BY COALESCE(ended_at, started_at) DESC, rowid DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _sqlite_path(self, raw_path: str | os.PathLike[str] | None) -> Path:
        if raw_path is None or str(raw_path).strip() == "":
            raw_path = ".commerce_state/traces.sqlite"
        path = Path(raw_path)
        if path.suffix.lower() == ".json":
            self.legacy_json_path = path
            path = path.with_suffix(".sqlite")
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _init_db(self) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trace_records (
                    trace_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    subject_id TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_trace_task ON trace_records(task_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_trace_updated ON trace_records(updated_at DESC)")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trace_steps (
                    step_id TEXT PRIMARY KEY,
                    trace_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    step_type TEXT NOT NULL,
                    owner_agent TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT,
                    ended_at TEXT,
                    latency_ms INTEGER,
                    retry_count INTEGER NOT NULL,
                    error_code TEXT,
                    input_json TEXT NOT NULL,
                    result_json TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_trace_steps_trace ON trace_steps(trace_id)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_trace_steps_status ON trace_steps(status)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_trace_steps_owner ON trace_steps(owner_agent)")

    def _load_legacy_json_if_needed(self, raw_path: str | os.PathLike[str] | None) -> None:
        legacy_path = self.legacy_json_path
        if legacy_path is None and raw_path is not None:
            candidate = Path(raw_path)
            if candidate.suffix.lower() == ".json":
                legacy_path = candidate
        if legacy_path is None or not legacy_path.exists():
            return
        with self._lock:
            count = self._conn.execute("SELECT COUNT(*) FROM trace_records").fetchone()[0]
        if count:
            return
        try:
            raw = json.loads(legacy_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for item in raw.get("items", []):
            try:
                self.save(TraceRecord.model_validate(item))
            except Exception:
                continue

    def _trim_locked(self) -> None:
        excess = self._conn.execute("SELECT COUNT(*) FROM trace_records").fetchone()[0] - self.max_items
        if excess <= 0:
            return
        self._conn.execute(
            """
            DELETE FROM trace_records
            WHERE trace_id IN (
                SELECT trace_id
                FROM trace_records
                ORDER BY updated_at ASC, rowid ASC
                LIMIT ?
            )
            """,
            (excess,),
        )
        self._conn.execute(
            """
            DELETE FROM trace_steps
            WHERE trace_id NOT IN (SELECT trace_id FROM trace_records)
            """
        )

    def _save_step_projection_locked(self, trace: TraceRecord) -> None:
        self._conn.execute("DELETE FROM trace_steps WHERE trace_id = ?", (trace.trace_id,))
        for step in trace.steps:
            latency_ms = None
            if step.started_at and step.ended_at:
                latency_ms = int((step.ended_at - step.started_at).total_seconds() * 1000)
            self._conn.execute(
                """
                INSERT INTO trace_steps (
                    step_id, trace_id, task_id, step_type, owner_agent, status,
                    started_at, ended_at, latency_ms, retry_count, error_code,
                    input_json, result_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(step_id) DO UPDATE SET
                    trace_id = excluded.trace_id,
                    task_id = excluded.task_id,
                    step_type = excluded.step_type,
                    owner_agent = excluded.owner_agent,
                    status = excluded.status,
                    started_at = excluded.started_at,
                    ended_at = excluded.ended_at,
                    latency_ms = excluded.latency_ms,
                    retry_count = excluded.retry_count,
                    error_code = excluded.error_code,
                    input_json = excluded.input_json,
                    result_json = excluded.result_json
                """,
                (
                    step.step_id,
                    trace.trace_id,
                    trace.task.task_id,
                    step.step_type,
                    step.owner_agent,
                    step.status,
                    step.started_at.isoformat() if step.started_at else None,
                    step.ended_at.isoformat() if step.ended_at else None,
                    latency_ms,
                    step.retry_count,
                    step.error_code,
                    json.dumps(step.input, ensure_ascii=False, default=str),
                    json.dumps(step.result, ensure_ascii=False, default=str),
                ),
            )

    def _row_to_trace(self, row: sqlite3.Row) -> TraceRecord:
        return TraceRecord.model_validate(json.loads(row["payload_json"]))

    def _loads(self, value: str | None, default: dict) -> dict:
        if not value:
            return default
        try:
            loaded = json.loads(value)
        except json.JSONDecodeError:
            return default
        return loaded if isinstance(loaded, dict) else default

    def _safe_row_to_trace(self, row: sqlite3.Row) -> TraceRecord | None:
        try:
            return self._row_to_trace(row)
        except Exception:
            return None
