import json
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess

from scripts.start_sophie import (
    BACKEND_HEALTH_URL,
    SophieLauncher,
    StartupError,
    ollama_has_model,
    run,
    wait_until_ready,
)


class RecordingRunner:
    def __init__(self, responses=None):
        self.commands = []
        self.responses = list(responses or [])

    def __call__(self, command, cwd):
        self.commands.append((command, cwd))
        if self.responses:
            return self.responses.pop(0)
        return CompletedProcess(command, 0, "", "")


class FakeProcess:
    def __init__(self):
        self.terminated = False
        self.killed = False

    def poll(self):
        return None

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed = True


class SophieStartupTest(unittest.TestCase):
    def test_launcher_uses_database_aware_health_endpoint(self):
        self.assertEqual(BACKEND_HEALTH_URL, "http://127.0.0.1:8020/sophie/health")

    def test_ollama_model_requires_exact_installed_name(self):
        payload = {"models": [{"name": "qwen3:8b"}, {"name": "qwen3:8b-latest"}]}

        self.assertTrue(ollama_has_model(payload, "qwen3:8b"))
        self.assertFalse(ollama_has_model(payload, "qwen3:4b"))

    def test_wait_until_ready_times_out_with_clear_error(self):
        with self.assertRaisesRegex(StartupError, "MySQL.*10 秒"):
            wait_until_ready(
                lambda: False,
                timeout_seconds=10,
                interval_seconds=0,
                description="MySQL",
                monotonic_values=iter([0, 5, 10]),
            )

    def test_preflight_starts_mysql_before_querying_ollama(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv/bin").mkdir(parents=True)
            (root / ".venv/bin/python").touch()
            (root / "AGI/frontend/react/node_modules").mkdir(parents=True)
            (root / "docker-compose.yml").touch()
            runner = RecordingRunner(
                [
                    CompletedProcess(["docker", "info"], 0, "", ""),
                    CompletedProcess(["docker", "compose"], 0, "", ""),
                    CompletedProcess(["docker", "compose"], 0, "", ""),
                    CompletedProcess(
                        ["docker", "compose"],
                        0,
                        json.dumps({"Service": "mysql", "State": "running", "Health": "healthy"}),
                        "",
                    ),
                ]
            )
            events = []
            launcher = SophieLauncher(
                root=root,
                runner=runner,
                which=lambda name: f"/usr/local/bin/{name}",
                get_json=lambda url: events.append(url) or {"models": [{"name": "qwen3:8b"}]},
                sleep=lambda _: None,
            )

            launcher.preflight()

        commands = [command for command, _ in runner.commands]
        self.assertIn("up", commands[2])
        self.assertIn("mysql", commands[2])
        self.assertEqual(events, ["http://127.0.0.1:11434/api/tags"])

    def test_preflight_rejects_missing_qwen_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv/bin").mkdir(parents=True)
            (root / ".venv/bin/python").touch()
            (root / "AGI/frontend/react/node_modules").mkdir(parents=True)
            (root / "docker-compose.yml").touch()
            runner = RecordingRunner(
                [
                    CompletedProcess(["docker", "info"], 0, "", ""),
                    CompletedProcess(["docker", "compose"], 0, "", ""),
                    CompletedProcess(["docker", "compose"], 0, "", ""),
                    CompletedProcess(
                        ["docker", "compose"],
                        0,
                        json.dumps({"Service": "mysql", "State": "running", "Health": "healthy"}),
                        "",
                    ),
                ]
            )
            launcher = SophieLauncher(
                root=root,
                runner=runner,
                which=lambda name: f"/usr/local/bin/{name}",
                get_json=lambda _: {"models": [{"name": "qwen3:4b"}]},
                sleep=lambda _: None,
            )

            with self.assertRaisesRegex(StartupError, "ollama pull qwen3:8b"):
                launcher.preflight()

    def test_preflight_rejects_missing_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv/bin").mkdir(parents=True)
            (root / ".venv/bin/python").touch()
            (root / "AGI/frontend/react/node_modules").mkdir(parents=True)
            (root / "docker-compose.yml").touch()
            runner = RecordingRunner(
                [
                    CompletedProcess(["docker", "info"], 0, "", ""),
                    CompletedProcess(["docker", "compose"], 0, "", ""),
                    CompletedProcess(["docker", "compose"], 0, "", ""),
                    CompletedProcess(
                        ["docker", "compose"],
                        0,
                        json.dumps({"Service": "mysql", "State": "running", "Health": "healthy"}),
                        "",
                    ),
                ]
            )
            launcher = SophieLauncher(
                root=root,
                runner=runner,
                which=lambda name: None if name == "node" else f"/usr/local/bin/{name}",
                get_json=lambda _: {"models": [{"name": "qwen3:8b"}]},
                sleep=lambda _: None,
            )

            with self.assertRaisesRegex(StartupError, "Node.js"):
                launcher.preflight()

    def test_application_start_reuses_healthy_services(self):
        spawned = []
        launcher = SophieLauncher(
            root=Path("/tmp/sophie"),
            get_text=lambda _: "ok",
            spawner=lambda command, cwd: spawned.append((command, cwd)),
            sleep=lambda _: None,
        )

        owned = launcher.ensure_application_ready()

        self.assertEqual(owned, [])
        self.assertEqual(spawned, [])

    def test_application_start_launches_missing_backend_and_frontend(self):
        spawned = []

        def spawn(command, cwd):
            process = FakeProcess()
            spawned.append((command, cwd, process))
            return process

        def get_text(url):
            if url.endswith("/sophie/health") and any("uvicorn" in item[0] for item in spawned):
                return '{"status":"ok"}'
            if url == "http://127.0.0.1:3020/" and any("dev" in item[0] for item in spawned):
                return "<title>Sophie</title>"
            raise OSError("not listening")

        launcher = SophieLauncher(
            root=Path("/tmp/sophie"),
            get_text=get_text,
            spawner=spawn,
            sleep=lambda _: None,
        )

        owned = launcher.ensure_application_ready()

        self.assertEqual(len(owned), 2)
        self.assertIn("AGI.main:app", spawned[0][0])
        self.assertEqual(spawned[0][1], Path("/tmp/sophie"))
        self.assertIn("dev", spawned[1][0])
        self.assertEqual(spawned[1][1], Path("/tmp/sophie/AGI/frontend/react"))

        launcher.stop_owned_processes(owned)
        self.assertTrue(all(process.terminated for _, _, process in spawned))

    def test_check_mode_verifies_without_starting_application_processes(self):
        calls = []

        class FakeLauncher:
            def preflight(self):
                calls.append("preflight")

            def require_application_ready(self):
                calls.append("require")

            def ensure_application_ready(self):
                calls.append("ensure")
                return []

        output = []

        owned = run(check_only=True, launcher=FakeLauncher(), output=output.append)

        self.assertEqual(calls, ["preflight", "require"])
        self.assertEqual(owned, [])
        self.assertEqual(output[-1], "Sophie 页面：http://127.0.0.1:3020")


if __name__ == "__main__":
    unittest.main()
