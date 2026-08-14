"""Durable time-trigger worker for Sophie's task module."""

from __future__ import annotations

import logging
import threading

from AGI.services.task_service import AGITaskService


logger = logging.getLogger(__name__)


class TaskAutomationWorker:
    def __init__(self, service: AGITaskService | None = None, poll_seconds: float = 1.0):
        self.service = service or AGITaskService()
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="sophie-task-automation",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def run_pending_once(self) -> list[str]:
        return self.service.trigger_due_tasks()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                triggered = self.run_pending_once()
                if triggered:
                    logger.info("Activated %d scheduled Sophie task(s)", len(triggered))
            except Exception as exc:
                logger.warning("Task automation iteration failed: %s", exc, exc_info=True)
            self._stop.wait(self.poll_seconds)


task_automation_worker = TaskAutomationWorker()
