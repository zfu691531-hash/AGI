import threading
import time


class RequestCancelled(RuntimeError):
    pass


class RequestControlService:
    def __init__(self):
        self._lock = threading.RLock()
        self._requests: dict[str, dict] = {}

    def start(self, request_id: str) -> None:
        with self._lock:
            current = self._requests.get(request_id)
            if current is None or current["status"] in {"completed", "failed"}:
                self._requests[request_id] = {
                    "event": threading.Event(), "status": "running", "updated_at": time.time(),
                }

    def cancel(self, request_id: str) -> dict:
        with self._lock:
            current = self._requests.setdefault(
                request_id,
                {"event": threading.Event(), "status": "pending", "updated_at": time.time()},
            )
            current["event"].set()
            current["status"] = "cancel_requested"
            current["updated_at"] = time.time()
            return {"request_id": request_id, "status": current["status"]}

    def raise_if_cancelled(self, request_id: str | None) -> None:
        if not request_id:
            return
        with self._lock:
            current = self._requests.get(request_id)
            cancelled = bool(current and current["event"].is_set())
        if cancelled:
            raise RequestCancelled("request_cancelled")

    def is_cancelled(self, request_id: str | None) -> bool:
        if not request_id:
            return False
        with self._lock:
            current = self._requests.get(request_id)
            return bool(current and current["event"].is_set())

    def finish(self, request_id: str | None, status: str) -> None:
        if not request_id:
            return
        with self._lock:
            current = self._requests.get(request_id)
            if current is not None:
                current["status"] = status
                current["updated_at"] = time.time()


request_control_service = RequestControlService()
