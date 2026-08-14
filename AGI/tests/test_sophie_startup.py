import json
import os
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import MagicMock, Mock, patch

import scripts.start_sophie as startup_module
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


def healthy_service(service):
    return CompletedProcess(
        ["docker", "compose", "ps", service],
        0,
        json.dumps({"Service": service, "State": "running", "Health": "healthy"}),
        "",
    )


def successful_preflight_responses():
    return [
        CompletedProcess(["docker", "info"], 0, "", ""),
        CompletedProcess(["docker", "compose", "version"], 0, "", ""),
        CompletedProcess(["docker", "compose", "up"], 0, "", ""),
        *(healthy_service(service) for service in ("mysql", "redis", "minio", "neo4j")),
        CompletedProcess(["docker", "compose", "run", "minio-init"], 0, "", ""),
        CompletedProcess(["docker", "compose", "up", "milvus-standalone"], 0, "", ""),
        healthy_service("milvus-standalone"),
    ]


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
    def test_frontend_manifest_pins_pnpm_version(self):
        root = Path(__file__).resolve().parents[2]
        manifest = json.loads((root / "AGI/frontend/react/package.json").read_text())

        self.assertEqual(manifest.get("packageManager"), "pnpm@11.7.0")

    def test_frontend_command_prefers_global_pnpm(self):
        launcher = SophieLauncher(
            which=lambda name: {
                "pnpm": "/usr/local/bin/pnpm",
                "corepack": "/usr/local/bin/corepack",
            }.get(name)
        )

        self.assertEqual(launcher.frontend_package_command(), ["/usr/local/bin/pnpm"])

    def test_frontend_command_falls_back_to_corepack(self):
        launcher = SophieLauncher(
            which=lambda name: "/usr/local/bin/corepack" if name == "corepack" else None
        )

        self.assertEqual(
            launcher.frontend_package_command(),
            ["/usr/local/bin/corepack", "pnpm"],
        )

    def test_frontend_command_explains_missing_package_manager(self):
        launcher = SophieLauncher(which=lambda _name: None)

        with self.assertRaisesRegex(StartupError, "Corepack.*pnpm"):
            launcher.frontend_package_command()

    def test_launcher_uses_database_aware_health_endpoint(self):
        self.assertEqual(BACKEND_HEALTH_URL, "http://127.0.0.1:8020/sophie/health")

    def test_worktree_reuses_primary_checkout_virtualenv(self):
        with tempfile.TemporaryDirectory() as tmp:
            primary = Path(tmp) / "ric-train"
            worktree = primary / ".worktrees/final"
            git_dir = primary / ".git/worktrees/final"
            (primary / ".venv/bin").mkdir(parents=True)
            (primary / ".venv/bin/python").touch()
            git_dir.mkdir(parents=True)
            worktree.mkdir(parents=True)
            (worktree / ".git").write_text(f"gitdir: {git_dir}\n", encoding="utf-8")

            launcher = SophieLauncher(root=worktree)

        self.assertEqual(launcher.shared_asset_root, primary.resolve())
        self.assertEqual(launcher.python_executable, primary.resolve() / ".venv/bin/python")

    def test_launcher_bridges_sophie_livekit_settings_for_worker_cli(self):
        keys = ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "NO_PROXY", "no_proxy")
        previous = {key: os.environ.get(key) for key in keys}
        try:
            for key in keys:
                os.environ.pop(key, None)
            with patch.dict(os.environ, {
                "AGI_LIVEKIT_URL": "ws://127.0.0.1:7880",
                "AGI_LIVEKIT_API_KEY": "test-key",
                "AGI_LIVEKIT_API_SECRET": "test-secret",
            }, clear=False):
                SophieLauncher._configure_livekit_environment()
                self.assertEqual(os.environ["LIVEKIT_URL"], "ws://127.0.0.1:7880")
                self.assertEqual(os.environ["LIVEKIT_API_KEY"], "test-key")
                self.assertEqual(os.environ["LIVEKIT_API_SECRET"], "test-secret")
                self.assertIn("127.0.0.1", os.environ["NO_PROXY"])
                self.assertIn("localhost", os.environ["no_proxy"])
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_ollama_model_requires_exact_installed_name(self):
        payload = {"models": [{"name": "qwen3:8b"}, {"name": "qwen3:8b-latest"}]}

        self.assertTrue(ollama_has_model(payload, "qwen3:8b"))
        self.assertFalse(ollama_has_model(payload, "qwen3:4b"))

    def test_local_health_requests_bypass_system_proxy(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"ready"
        opener = Mock()
        opener.open.return_value = response
        with patch.object(startup_module.urllib.request, "build_opener", return_value=opener) as build_opener:
            self.assertEqual(startup_module._get_text("http://127.0.0.1:8020/health"), "ready")

        proxy_handler = build_opener.call_args.args[0]
        self.assertEqual(proxy_handler.proxies, {})

    def test_wait_until_ready_times_out_with_clear_error(self):
        with self.assertRaisesRegex(StartupError, "MySQL.*10 秒"):
            wait_until_ready(
                lambda: False,
                timeout_seconds=10,
                interval_seconds=0,
                description="MySQL",
                monotonic_values=iter([0, 5, 10]),
            )

    def test_preflight_starts_core_data_services_before_querying_ollama(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv/bin").mkdir(parents=True)
            (root / ".venv/bin/python").touch()
            (root / "AGI/frontend/react/node_modules").mkdir(parents=True)
            (root / "docker-compose.yml").touch()
            runner = RecordingRunner(successful_preflight_responses())
            events = []
            launcher = SophieLauncher(
                root=root,
                runner=runner,
                which=lambda name: f"/usr/local/bin/{name}",
                get_json=lambda url: events.append(url) or {"models": [{"name": "qwen3:8b"}, {"name": "bge-m3:latest"}]},
                sleep=lambda _: None,
            )

            launcher.preflight()

        commands = [command for command, _ in runner.commands]
        self.assertIn("up", commands[2])
        for service in ("mysql", "redis", "minio", "neo4j"):
            self.assertIn(service, commands[2])
        self.assertIn("minio-init", commands[7])
        self.assertIn("milvus-standalone", commands[8])
        self.assertEqual(events, ["http://127.0.0.1:11434/api/tags"])

    def test_preflight_rejects_missing_qwen_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv/bin").mkdir(parents=True)
            (root / ".venv/bin/python").touch()
            (root / "AGI/frontend/react/node_modules").mkdir(parents=True)
            (root / "docker-compose.yml").touch()
            runner = RecordingRunner(successful_preflight_responses())
            launcher = SophieLauncher(
                root=root,
                runner=runner,
                which=lambda name: f"/usr/local/bin/{name}",
                get_json=lambda _: {"models": [{"name": "qwen3:4b"}]},
                sleep=lambda _: None,
            )

            with self.assertRaisesRegex(StartupError, "ollama pull qwen3:8b"):
                launcher.preflight()

    def test_ollama_readiness_retries_transient_timeout(self):
        responses = iter([TimeoutError("busy"), {"models": [{"name": "qwen3:8b"}, {"name": "bge-m3:latest"}]}])

        def get_json(_url):
            result = next(responses)
            if isinstance(result, Exception):
                raise result
            return result

        launcher = SophieLauncher(get_json=get_json, sleep=lambda _: None)

        launcher._require_ollama_models()

    def test_missing_frontend_rejects_missing_node(self):
        def get_text(url):
            if url.endswith("/sophie/health") or ":7880" in url or ":8081" in url:
                return '{"status":"ok"}'
            raise OSError("frontend not listening")

        launcher = SophieLauncher(
            root=Path("/tmp/sophie"),
            which=lambda name: None if name == "node" else f"/usr/local/bin/{name}",
            get_text=get_text,
            listener_workdirs=lambda port: {Path("/tmp/sophie")} if port == 8020 else set(),
            sleep=lambda _: None,
        )

        with self.assertRaisesRegex(StartupError, "Node.js"):
            launcher.ensure_application_ready()

    def test_preflight_does_not_require_frontend_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv/bin").mkdir(parents=True)
            (root / ".venv/bin/python").touch()
            (root / "AGI/frontend/react/node_modules").mkdir(parents=True)
            (root / "docker-compose.yml").touch()
            runner = RecordingRunner(successful_preflight_responses())
            launcher = SophieLauncher(
                root=root,
                runner=runner,
                which=lambda name: (
                    f"/usr/local/bin/{name}" if name in {"docker", "ollama"} else None
                ),
                get_json=lambda _: {"models": [{"name": "qwen3:8b"}, {"name": "bge-m3:latest"}]},
                sleep=lambda _: None,
            )

            launcher.preflight()

    def test_application_start_reuses_healthy_services(self):
        spawned = []
        root = Path("/tmp/sophie")
        launcher = SophieLauncher(
            root=root,
            get_text=lambda _: "ok",
            listener_workdirs=lambda port: {
                root if port == 8020 else root / "AGI/frontend/react"
            },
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
            if ":7880" in url and any("livekit-server" in " ".join(item[0]) for item in spawned):
                return "OK"
            if url.endswith("/sophie/health") and any("uvicorn" in item[0] for item in spawned):
                return '{"status":"ok"}'
            if ":8081" in url and any("Sophie.voice.livekit_agent" in item[0] for item in spawned):
                return "OK"
            if url == "http://127.0.0.1:3020/" and any(
                cwd == Path("/tmp/sophie/AGI/frontend/react") for _, cwd, _ in spawned
            ):
                return "<title>Sophie</title>"
            raise OSError("not listening")

        root = Path("/tmp/sophie")

        def listener_workdirs(port):
            if port == 8020 and any("uvicorn" in item[0] for item in spawned):
                return {root}
            if port == 3020 and any("dev" in item[0] for item in spawned):
                return {root / "AGI/frontend/react"}
            return set()

        launcher = SophieLauncher(
            root=root,
            get_text=get_text,
            listener_workdirs=listener_workdirs,
            spawner=spawn,
            sleep=lambda _: None,
        )

        owned = launcher.ensure_application_ready()

        self.assertEqual(len(owned), 4)
        self.assertIn("livekit-server", spawned[0][0][0])
        self.assertIn("AGI.main:app", spawned[1][0])
        self.assertEqual(spawned[1][1], Path("/tmp/sophie"))
        self.assertIn("Sophie.voice.livekit_agent", spawned[2][0])
        self.assertIn("dev", spawned[3][0])
        self.assertEqual(spawned[3][1], Path("/tmp/sophie/AGI/frontend/react"))

        launcher.stop_owned_processes(owned)
        self.assertTrue(all(process.terminated for _, _, process in spawned))

    def test_application_start_uses_corepack_when_frontend_is_missing(self):
        spawned = []

        def spawn(command, cwd):
            process = FakeProcess()
            spawned.append((command, cwd, process))
            return process

        def get_text(url):
            if url.endswith("/sophie/health") or ":7880" in url or ":8081" in url:
                return '{"status":"ok"}'
            if any("dev" in command for command, _, _ in spawned):
                return "<title>Sophie</title>"
            raise OSError("frontend not listening")

        launcher = SophieLauncher(
            root=Path("/tmp/sophie"),
            which=lambda name: {
                "node": "/usr/local/bin/node",
                "corepack": "/usr/local/bin/corepack",
            }.get(name),
            get_text=get_text,
            listener_workdirs=lambda port: {
                Path("/tmp/sophie")
                if port == 8020
                else Path("/tmp/sophie/AGI/frontend/react")
            },
            spawner=spawn,
            sleep=lambda _: None,
        )

        launcher.ensure_application_ready()

        self.assertEqual(
            spawned[0][0],
            [
                "/usr/local/bin/corepack",
                "pnpm",
                "dev",
                "--host",
                "127.0.0.1",
                "--port",
                "3020",
            ],
        )

    def test_application_start_rejects_backend_from_another_worktree(self):
        launcher = SophieLauncher(
            root=Path("/tmp/current-worktree"),
            get_text=lambda _: '{"status":"ok"}',
            listener_workdirs=lambda port: {
                Path("/tmp/old-worktree") if port == 8020 else Path("/tmp/current-worktree")
            },
            sleep=lambda _: None,
        )

        with self.assertRaisesRegex(
            StartupError, "端口 8020 已被其他项目实例占用.*old-worktree.*current-worktree"
        ):
            launcher.ensure_application_ready()

    def test_check_mode_rejects_frontend_from_another_worktree(self):
        root = Path("/tmp/current-worktree")
        launcher = SophieLauncher(
            root=root,
            get_text=lambda _: "ready",
            listener_workdirs=lambda port: {
                root if port == 8020 else Path("/tmp/old-worktree/AGI/frontend/react")
            },
        )

        with self.assertRaisesRegex(StartupError, "端口 3020 已被其他项目实例占用"):
            launcher.require_application_ready()

    def test_ready_response_without_listener_identity_is_rejected(self):
        launcher = SophieLauncher(
            root=Path("/tmp/current-worktree"),
            get_text=lambda _: "ready",
            listener_workdirs=lambda _port: set(),
        )

        with self.assertRaisesRegex(StartupError, "无法确认其属于当前项目实例"):
            launcher.ensure_application_ready()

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
