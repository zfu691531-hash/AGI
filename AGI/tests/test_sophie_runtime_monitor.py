import tempfile
import unittest
from pathlib import Path

from Sophie.observability.runtime_monitor import SophieRuntimeMonitor


class SophieRuntimeMonitorTest(unittest.TestCase):
    def test_records_structured_events_and_returns_newest_first(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            monitor = SophieRuntimeMonitor(Path(temp_dir) / "events.jsonl", Path(temp_dir) / "voice.json")
            monitor.record("router", "route.completed", status="success", details={"kind": "weather"})
            monitor.record("executor", "action.completed", status="success", duration_ms=12)

            events = monitor.list_events(limit=10)

        self.assertEqual([event["component"] for event in events], ["executor", "router"])
        self.assertEqual(events[0]["duration_ms"], 12)

    def test_redacts_sensitive_fields_and_does_not_store_prompt_text(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            log_path = Path(temp_dir) / "events.jsonl"
            monitor = SophieRuntimeMonitor(log_path, Path(temp_dir) / "voice.json")
            monitor.record(
                "api",
                "request.failed",
                details={"password": "abc", "api_token": "secret", "kind": "chat"},
            )

            raw = log_path.read_text(encoding="utf-8")

        self.assertNotIn("abc", raw)
        self.assertNotIn("secret", raw)
        self.assertIn("[REDACTED]", raw)

    def test_voice_listener_is_off_by_default_and_tracks_lifecycle(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            monitor = SophieRuntimeMonitor(Path(temp_dir) / "events.jsonl", Path(temp_dir) / "voice.json")
            self.assertFalse(monitor.status()["voice_listener"]["active"])

            monitor.set_voice_listener(active=True, pid=123)
            self.assertTrue(monitor.status(process_checker=lambda _pid: True)["voice_listener"]["active"])

            monitor.set_voice_listener(active=False)
            self.assertFalse(monitor.status()["voice_listener"]["active"])


if __name__ == "__main__":
    unittest.main()
