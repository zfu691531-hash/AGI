from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from subprocess import CompletedProcess, Popen
from typing import Callable, Iterable, Protocol


OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
BACKEND_HEALTH_URL = "http://127.0.0.1:8020/sophie/health"
FRONTEND_URL = "http://127.0.0.1:3020/"
BACKEND_PORT = 8020
FRONTEND_PORT = 3020
LIVEKIT_HEALTH_URL = "http://127.0.0.1:7880/"
VOICE_AGENT_HEALTH_URL = "http://127.0.0.1:8081/"
CORE_COMPOSE_SERVICES = {
    "mysql": "MySQL",
    "redis": "Redis",
    "minio": "MinIO",
    "neo4j": "Neo4j",
    "milvus-standalone": "Milvus",
}


class StartupError(RuntimeError):
    """Raised when Sophie cannot reach a user-ready startup state."""


def ollama_has_model(payload: dict, model_name: str) -> bool:
    return any(model.get("name") == model_name for model in payload.get("models", []))


def wait_until_ready(
    check: Callable[[], bool],
    timeout_seconds: float,
    interval_seconds: float = 0.25,
    description: str = "服务",
    monotonic_values: Iterable[float] | None = None,
    sleeper: Callable[[float], None] = time.sleep,
) -> None:
    clock = iter(monotonic_values) if monotonic_values is not None else None

    def now() -> float:
        return next(clock) if clock is not None else time.monotonic()

    started = now()
    while True:
        if check():
            return
        if now() - started >= timeout_seconds:
            timeout_value = float(timeout_seconds)
            timeout = int(timeout_value) if timeout_value.is_integer() else timeout_value
            raise StartupError(f"{description} 在 {timeout} 秒内没有就绪。")
        sleeper(interval_seconds)


def _run_command(command: list[str], cwd: Path) -> CompletedProcess:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)


def _get_json(url: str) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=3) as response:
        return json.load(response)


def _get_text(url: str) -> str:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=3) as response:
        return response.read().decode("utf-8")


def _spawn(command: list[str], cwd: Path) -> Popen:
    return subprocess.Popen(command, cwd=cwd)


def _listener_workdirs(port: int) -> set[Path]:
    """Return working directories for processes listening on a local TCP port."""
    lsof = shutil.which("lsof")
    if not lsof:
        raise StartupError("缺少命令 lsof，无法确认 Sophie 端口所属的项目实例。")
    listeners = subprocess.run(
        [
            lsof,
            "-nP",
            f"-iTCP:{port}",
            "-sTCP:LISTEN",
            "-Fp",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if listeners.returncode not in {0, 1}:
        detail = listeners.stderr.strip()
        raise StartupError(
            f"无法确认端口 {port} 所属的项目实例" + (f"：{detail}" if detail else "。")
        )
    pids = {
        line[1:]
        for line in listeners.stdout.splitlines()
        if line.startswith("p") and line[1:].isdigit()
    }
    workdirs: set[Path] = set()
    for pid in pids:
        process = subprocess.run(
            [lsof, "-a", "-p", pid, "-d", "cwd", "-Fn"],
            capture_output=True,
            text=True,
            check=False,
        )
        if process.returncode != 0:
            continue
        workdirs.update(
            Path(line[1:]).resolve()
            for line in process.stdout.splitlines()
            if line.startswith("n/")
        )
    return workdirs


class OwnedProcess(Protocol):
    def poll(self): ...
    def terminate(self): ...
    def wait(self, timeout=None): ...
    def kill(self): ...


class SophieLauncher:
    def __init__(
        self,
        root: Path | None = None,
        runner: Callable[[list[str], Path], CompletedProcess] = _run_command,
        which: Callable[[str], str | None] = shutil.which,
        get_json: Callable[[str], dict] = _get_json,
        get_text: Callable[[str], str] = _get_text,
        spawner: Callable[[list[str], Path], OwnedProcess] = _spawn,
        listener_workdirs: Callable[[int], set[Path]] = _listener_workdirs,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.root = root or Path(__file__).resolve().parents[1]
        self.shared_asset_root = self._resolve_shared_asset_root()
        self.python_executable = self._resolve_python_executable()
        self._load_shared_environment()
        self._configure_livekit_environment()
        self.runner = runner
        self.which = which
        self.get_json = get_json
        self.get_text = get_text
        self.spawner = spawner
        self.listener_workdirs = listener_workdirs
        self.sleep = sleep
        self.compose_file = self.root / "docker-compose.yml"
        self.compose_project_name = self._resolve_compose_project_name()

    def preflight(self) -> None:
        self._require_local_assets()
        docker = self._require_command("docker")
        self._require_command("ollama")

        self._require_success([docker, "info"], "Docker Desktop 尚未运行")
        self._require_success([docker, "compose", "version"], "Docker Compose 不可用")
        self._require_success(
            self._compose_command(docker, "up", "-d", "mysql", "redis", "minio", "neo4j"),
            "Sophie 本地数据服务启动失败",
        )
        for service in ("mysql", "redis", "minio", "neo4j"):
            self._wait_for_compose_service(service, timeout_seconds=120)

        self._require_success(
            self._compose_command(docker, "run", "--rm", "minio-init"),
            "MinIO 本地存储桶初始化失败",
        )
        self._require_success(
            self._compose_command(docker, "up", "-d", "milvus-standalone"),
            "Milvus 容器启动失败",
        )
        self._wait_for_compose_service("milvus-standalone", timeout_seconds=180)

        self._require_ollama_models()

    def preflight_check(self) -> None:
        """Verify existing dependencies without mutating Docker state."""
        self._require_local_assets()
        docker = self._require_command("docker")
        self._require_command("ollama")
        self._require_success([docker, "info"], "Docker Desktop 尚未运行")
        self._require_success([docker, "compose", "version"], "Docker Compose 不可用")
        missing = [
            CORE_COMPOSE_SERVICES[service]
            for service in CORE_COMPOSE_SERVICES
            if not self._compose_service_is_healthy(service)
        ]
        if missing:
            raise StartupError(
                f"本地数据服务尚未就绪：{'、'.join(missing)}；"
                "--check 不会启动容器，请先运行 Sophie 启动器。"
            )
        self._require_ollama_models()

    def ensure_application_ready(self) -> list[OwnedProcess]:
        owned: list[OwnedProcess] = []
        try:
            if not self._url_is_ready(LIVEKIT_HEALTH_URL):
                livekit_server = self._require_command(
                    "livekit-server",
                    "缺少 LiveKit Server，请先安装本地实时语音服务。",
                )
                livekit = self.spawner(
                    [
                        livekit_server,
                        "--dev",
                        "--bind",
                        "127.0.0.1",
                        "--redis-host",
                        "127.0.0.1:6379",
                    ],
                    self.root,
                )
                owned.append(livekit)
                self._wait_for_url(LIVEKIT_HEALTH_URL, livekit, "LiveKit 实时通话服务")

            if not self._service_is_ready(
                BACKEND_HEALTH_URL, BACKEND_PORT, self.root, "Sophie 后端"
            ):
                backend = self.spawner(
                    [
                        str(self.python_executable),
                        "-m",
                        "uvicorn",
                        "AGI.main:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "8020",
                    ],
                    self.root,
                )
                owned.append(backend)
                self._wait_for_service(
                    BACKEND_HEALTH_URL,
                    BACKEND_PORT,
                    self.root,
                    backend,
                    "Sophie 后端",
                )

            frontend_root = self.root / "AGI/frontend/react"
            if not self._url_is_ready(VOICE_AGENT_HEALTH_URL):
                voice_agent = self.spawner(
                    [
                        str(self.python_executable),
                        "-m",
                        "Sophie.voice.livekit_agent",
                        "dev",
                    ],
                    self.root,
                )
                owned.append(voice_agent)
                self._wait_for_url(VOICE_AGENT_HEALTH_URL, voice_agent, "Sophie 实时语音 Agent")

            if not self._service_is_ready(
                FRONTEND_URL, FRONTEND_PORT, frontend_root, "Sophie 前端"
            ):
                self._require_command("node", "缺少 Node.js。请先安装 Node.js 后重试。")
                package_command = self.frontend_package_command()
                frontend = self.spawner(
                    package_command
                    + [
                        "dev",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "3020",
                    ],
                    self.root / "AGI/frontend/react",
                )
                owned.append(frontend)
                self._wait_for_service(
                    FRONTEND_URL,
                    FRONTEND_PORT,
                    frontend_root,
                    frontend,
                    "Sophie 前端",
                )
        except Exception:
            self.stop_owned_processes(owned)
            raise
        return owned

    def require_application_ready(self) -> None:
        missing = []
        if not self._service_is_ready(
            BACKEND_HEALTH_URL, BACKEND_PORT, self.root, "Sophie 后端"
        ):
            missing.append("后端 http://127.0.0.1:8020")
        if not self._service_is_ready(
            FRONTEND_URL,
            FRONTEND_PORT,
            self.root / "AGI/frontend/react",
            "Sophie 前端",
        ):
            missing.append("前端 http://127.0.0.1:3020")
        if not self._url_is_ready(LIVEKIT_HEALTH_URL):
            missing.append("LiveKit http://127.0.0.1:7880")
        if not self._url_is_ready(VOICE_AGENT_HEALTH_URL):
            missing.append("实时语音 Agent http://127.0.0.1:8081")
        if missing:
            raise StartupError("尚未就绪：" + "、".join(missing))

    def _url_is_ready(self, url: str) -> bool:
        try:
            return bool(self.get_text(url))
        except Exception:
            return False

    def _service_is_ready(
        self,
        url: str,
        port: int,
        expected_workdir: Path,
        description: str,
    ) -> bool:
        if not self._url_is_ready(url):
            return False

        expected = expected_workdir.resolve()
        owners = {path.resolve() for path in self.listener_workdirs(port)}
        if expected in owners:
            return True

        if owners:
            owner_text = "、".join(sorted(str(path) for path in owners))
            raise StartupError(
                f"{description}端口 {port} 已被其他项目实例占用：{owner_text}；"
                f"当前项目实例：{expected}。请先停止旧实例。"
            )
        raise StartupError(
            f"{description}端口 {port} 有响应，但无法确认其属于当前项目实例 {expected}。"
        )

    def _wait_for_url(
        self,
        url: str,
        process: OwnedProcess,
        description: str,
    ) -> None:
        def check() -> bool:
            exit_code = process.poll()
            if exit_code is not None:
                raise StartupError(f"{description}启动进程提前退出，退出码 {exit_code}。")
            return self._url_is_ready(url)

        wait_until_ready(
            check,
            timeout_seconds=90,
            interval_seconds=0.5,
            description=description,
            sleeper=self.sleep,
        )

    def _wait_for_service(
        self,
        url: str,
        port: int,
        expected_workdir: Path,
        process: OwnedProcess,
        description: str,
    ) -> None:
        def check() -> bool:
            exit_code = process.poll()
            if exit_code is not None:
                raise StartupError(f"{description}启动进程提前退出，退出码 {exit_code}。")
            return self._service_is_ready(url, port, expected_workdir, description)

        wait_until_ready(
            check,
            timeout_seconds=90,
            interval_seconds=0.5,
            description=description,
            sleeper=self.sleep,
        )

    @staticmethod
    def stop_owned_processes(processes: list[OwnedProcess]) -> None:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for process in reversed(processes):
            if process.poll() is not None:
                continue
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()

    def _require_local_assets(self) -> None:
        required = {
            self.python_executable: "缺少项目虚拟环境 .venv",
            self.root / "AGI/frontend/react/node_modules": "缺少前端依赖，请先在 AGI/frontend/react 运行 pnpm install",
            self.compose_file: "缺少 docker-compose.yml",
        }
        for path, message in required.items():
            if not path.exists():
                raise StartupError(message)

    def _resolve_shared_asset_root(self) -> Path:
        """Use the primary checkout for ignored runtime assets from a Git worktree."""
        git_marker = self.root / ".git"
        if not git_marker.is_file():
            return self.root
        try:
            marker = git_marker.read_text(encoding="utf-8").strip()
            if marker.startswith("gitdir:"):
                git_dir = Path(marker.split(":", 1)[1].strip()).resolve()
                if git_dir.parent.name == "worktrees" and len(git_dir.parents) >= 3:
                    return git_dir.parents[2]
        except OSError:
            pass
        return self.root

    def _resolve_python_executable(self) -> Path:
        local = self.root / ".venv/bin/python"
        return local if local.exists() else self.shared_asset_root / ".venv/bin/python"

    def _load_shared_environment(self) -> None:
        """Let worktree launches inherit the primary checkout's ignored .env file."""
        if self.shared_asset_root == self.root or (self.root / ".env").exists():
            return
        env_file = self.shared_asset_root / ".env"
        if not env_file.is_file():
            return
        try:
            from dotenv import load_dotenv

            load_dotenv(env_file, override=False)
        except ImportError:
            # The normal project environment includes python-dotenv via
            # pydantic-settings. Preflight will surface any missing settings.
            pass

    @staticmethod
    def _configure_livekit_environment() -> None:
        """Bridge Sophie-prefixed settings to the LiveKit worker CLI contract."""
        mappings = {
            "LIVEKIT_URL": ("AGI_LIVEKIT_URL", "ws://127.0.0.1:7880"),
            "LIVEKIT_API_KEY": ("AGI_LIVEKIT_API_KEY", "devkey"),
            "LIVEKIT_API_SECRET": ("AGI_LIVEKIT_API_SECRET", "secret"),
        }
        for target, (source, fallback) in mappings.items():
            os.environ.setdefault(target, os.environ.get(source, fallback))
        for key in ("NO_PROXY", "no_proxy"):
            current = [item.strip() for item in os.environ.get(key, "").split(",") if item.strip()]
            for loopback in ("127.0.0.1", "localhost", "::1"):
                if loopback not in current:
                    current.append(loopback)
            os.environ[key] = ",".join(current)

    def frontend_package_command(self) -> list[str]:
        pnpm = self.which("pnpm")
        if pnpm:
            return [pnpm]
        corepack = self.which("corepack")
        if corepack:
            return [corepack, "pnpm"]
        raise StartupError(
            "缺少前端包管理器。请启用 Node.js 自带的 Corepack，"
            "或按 pnpm 官方说明安装 pnpm 后重试。"
        )

    def _require_command(self, name: str, missing_message: str | None = None) -> str:
        path = self.which(name)
        if not path:
            raise StartupError(missing_message or f"缺少命令 {name}，请先安装后重试。")
        return path

    def _require_success(self, command: list[str], message: str) -> CompletedProcess:
        result = self.runner(command, self.root)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise StartupError(f"{message}：{detail}" if detail else message)
        return result

    def _compose_service_is_healthy(self, service: str) -> bool:
        docker = self._require_command("docker")
        result = self.runner(
            self._compose_command(docker, "ps", "--format", "json", service),
            self.root,
        )
        if result.returncode != 0:
            return False
        for record in self._parse_compose_records(result.stdout):
            if record.get("Service") == service:
                return record.get("State") == "running" and record.get("Health") == "healthy"
        return False

    def _mysql_is_healthy(self) -> bool:
        """Compatibility wrapper for existing callers and tests."""
        return self._compose_service_is_healthy("mysql")

    def _wait_for_compose_service(self, service: str, timeout_seconds: float) -> None:
        wait_until_ready(
            lambda: self._compose_service_is_healthy(service),
            timeout_seconds=timeout_seconds,
            interval_seconds=1,
            description=CORE_COMPOSE_SERVICES[service],
            sleeper=self.sleep,
        )

    def _require_ollama_models(self) -> None:
        payload: dict = {}

        def load_models() -> bool:
            nonlocal payload
            try:
                payload = self.get_json(OLLAMA_TAGS_URL)
                return True
            except Exception:
                return False

        try:
            wait_until_ready(
                load_models,
                timeout_seconds=30,
                interval_seconds=1,
                description="Ollama",
                sleeper=self.sleep,
            )
        except StartupError as exc:
            raise StartupError("Ollama 尚未响应。请确认 Ollama App 已启动。") from exc
        if not ollama_has_model(payload, "qwen3:8b"):
            raise StartupError("缺少本地隐私模型 qwen3:8b。请先运行：ollama pull qwen3:8b")
        if not ollama_has_model(payload, "bge-m3:latest"):
            raise StartupError("缺少本地知识库模型 bge-m3。请先运行：ollama pull bge-m3")

    def _compose_command(self, docker: str, *args: str) -> list[str]:
        return [
            docker,
            "compose",
            "--project-name",
            self.compose_project_name,
            "-f",
            str(self.compose_file),
            *args,
        ]

    def _resolve_compose_project_name(self) -> str:
        """Share the main checkout's Compose project from every Git worktree."""
        repository_name = self.root.name
        git_marker = self.root / ".git"
        if git_marker.is_file():
            try:
                marker = git_marker.read_text(encoding="utf-8").strip()
                if marker.startswith("gitdir:"):
                    git_dir = Path(marker.split(":", 1)[1].strip()).resolve()
                    if git_dir.parent.name == "worktrees" and len(git_dir.parents) >= 3:
                        repository_name = git_dir.parents[2].name
            except OSError:
                pass
        normalized = re.sub(r"[^a-z0-9_-]+", "-", repository_name.lower()).strip("-_")
        return normalized or "sophie"

    @staticmethod
    def _parse_compose_records(output: str) -> list[dict]:
        stripped = output.strip()
        if not stripped:
            return []
        try:
            value = json.loads(stripped)
            return value if isinstance(value, list) else [value]
        except json.JSONDecodeError:
            records = []
            for line in stripped.splitlines():
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    return []
            return records


def run(
    check_only: bool = False,
    launcher: SophieLauncher | None = None,
    output: Callable[[str], None] = print,
) -> list[OwnedProcess]:
    active_launcher = launcher or SophieLauncher()
    output("正在准备 Sophie 最小文字环境…")
    if check_only:
        getattr(active_launcher, "preflight_check", active_launcher.preflight)()
    else:
        active_launcher.preflight()
    output("MySQL：就绪")
    output("Redis / MinIO / Milvus / Neo4j：就绪")
    output("Ollama qwen3:8b 隐私脱敏：就绪")
    output("Ollama bge-m3 知识库向量：就绪")

    if check_only:
        active_launcher.require_application_ready()
        owned: list[OwnedProcess] = []
    else:
        owned = active_launcher.ensure_application_ready()

    output("Sophie 后端：就绪")
    output("Sophie 实时语音：就绪")
    output("Sophie 前端：就绪")
    output(f"Sophie 页面：{FRONTEND_URL.rstrip('/')}")
    return owned


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="启动 Sophie 阶段 2 最小文字闭环")
    parser.add_argument(
        "--check",
        action="store_true",
        help="准备最小依赖并检查已经运行的前后端，不启动新的应用进程",
    )
    args = parser.parse_args(argv)
    launcher = SophieLauncher()
    owned: list[OwnedProcess] = []
    try:
        owned = run(check_only=args.check, launcher=launcher)
        if not owned:
            return 0
        print("按 Ctrl-C 停止本次启动器创建的 Sophie 前后端进程。")
        while True:
            for process in owned:
                exit_code = process.poll()
                if exit_code is not None:
                    raise StartupError(f"Sophie 子进程意外退出，退出码 {exit_code}。")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n正在停止 Sophie…")
        return 0
    except StartupError as exc:
        print(f"启动失败：{exc}", file=sys.stderr)
        return 1
    finally:
        launcher.stop_owned_processes(owned)


if __name__ == "__main__":
    raise SystemExit(main())
