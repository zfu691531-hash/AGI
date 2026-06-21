from __future__ import annotations

import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.multistore.yml"
SMOKE_DIR = ROOT / ".smoke"
DEFAULT_DB_PATH = SMOKE_DIR / "multistore-smoke.db"
DEFAULT_API_HOST = "127.0.0.1"
DEFAULT_API_PORT = 8025
EXCERPT_LIMIT = 500

warnings.filterwarnings("ignore", message=".*ORM-style PyMilvus API.*")


class SmokeAssertionError(AssertionError):
    pass


@dataclass(frozen=True)
class RuntimePolicy:
    stop_api: bool
    cleanup_infra: bool


@dataclass(frozen=True)
class StorePorts:
    minio_api: int = 9000
    minio_console: int = 9001
    neo4j_http: int = 7474
    neo4j_bolt: int = 7687
    milvus: int = 19530


@dataclass
class ApiProcess:
    process: subprocess.Popen
    log_path: Path
    log_file: Any


def parse_minio_uri(uri: str) -> tuple[str, str]:
    prefix = "minio://"
    if not uri.startswith(prefix):
        raise ValueError(f"not a MinIO URI: {uri}")
    remainder = uri[len(prefix) :]
    bucket, sep, key = remainder.partition("/")
    if not bucket or not sep or not key:
        raise ValueError(f"MinIO URI must include bucket and key: {uri}")
    return bucket, key


def resolve_runtime_policy(cleanup: bool, keep: bool) -> RuntimePolicy:
    if cleanup and keep:
        raise ValueError("--cleanup and --keep cannot be used together")
    if keep:
        return RuntimePolicy(stop_api=False, cleanup_infra=False)
    if cleanup:
        return RuntimePolicy(stop_api=True, cleanup_infra=True)
    return RuntimePolicy(stop_api=True, cleanup_infra=False)


def bool_text(value: bool) -> str:
    return "true" if value else "false"


def is_port_available(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def choose_available_port(preferred: int, used: set[int]) -> int:
    if preferred not in used and is_port_available(preferred):
        used.add(preferred)
        return preferred
    candidate = max(preferred + 10000, 10000)
    while candidate < 65535:
        if candidate not in used and is_port_available(candidate):
            used.add(candidate)
            return candidate
        candidate += 1
    raise RuntimeError(f"no available host port found for preferred port {preferred}")


def resolve_store_ports(args: argparse.Namespace) -> StorePorts:
    requested = StorePorts(
        minio_api=args.minio_port,
        minio_console=args.minio_console_port,
        neo4j_http=args.neo4j_http_port,
        neo4j_bolt=args.neo4j_bolt_port,
        milvus=args.milvus_port,
    )
    if not args.start_infra or not args.auto_ports:
        return requested

    used: set[int] = set()
    resolved = StorePorts(
        minio_api=choose_available_port(requested.minio_api, used),
        minio_console=choose_available_port(requested.minio_console, used),
        neo4j_http=choose_available_port(requested.neo4j_http, used),
        neo4j_bolt=choose_available_port(requested.neo4j_bolt, used),
        milvus=choose_available_port(requested.milvus, used),
    )
    if resolved != requested:
        print(
            "auto_ports="
            + json.dumps(
                {
                    "minio_api": resolved.minio_api,
                    "minio_console": resolved.minio_console,
                    "neo4j_http": resolved.neo4j_http,
                    "neo4j_bolt": resolved.neo4j_bolt,
                    "milvus": resolved.milvus,
                },
                sort_keys=True,
            ),
            flush=True,
        )
    return resolved


def compose_env(ports: StorePorts) -> dict[str, str]:
    env = os.environ.copy()
    env["MEMORY_MINIO_API_PORT"] = str(ports.minio_api)
    env["MEMORY_MINIO_CONSOLE_PORT"] = str(ports.minio_console)
    env["MEMORY_NEO4J_HTTP_PORT"] = str(ports.neo4j_http)
    env["MEMORY_NEO4J_BOLT_PORT"] = str(ports.neo4j_bolt)
    env["MEMORY_MILVUS_PORT"] = str(ports.milvus)
    return env


def run_command(
    command: list[str],
    *,
    cwd: Path = ROOT,
    timeout: int | None = None,
    env: dict[str, str] | None = None,
) -> None:
    print("+ " + " ".join(command), flush=True)
    subprocess.run(command, cwd=str(cwd), check=True, timeout=timeout, env=env)


def compose_command(compose_file: Path, *args: str) -> list[str]:
    return ["docker", "compose", "-f", str(compose_file), *args]


def wait_until(name: str, probe: Callable[[], Any], *, timeout: int, interval: float = 2.0) -> Any:
    deadline = time.monotonic() + timeout
    last_error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            result = probe()
            print(f"{name} ready", flush=True)
            return result
        except Exception as exc:  # pragma: no cover - diagnostic path.
            last_error = exc
            time.sleep(interval)
    raise TimeoutError(f"timed out waiting for {name}: {last_error}")


def wait_for_minio(timeout: int, ports: StorePorts) -> None:
    from minio import Minio

    def probe() -> None:
        client = Minio(f"127.0.0.1:{ports.minio_api}", access_key="admin", secret_key="admin123456", secure=False)
        client.list_buckets()

    wait_until("MinIO", probe, timeout=timeout)


def wait_for_neo4j(timeout: int, ports: StorePorts) -> None:
    from neo4j import GraphDatabase

    def probe() -> None:
        driver = GraphDatabase.driver(f"bolt://127.0.0.1:{ports.neo4j_bolt}", auth=("neo4j", "password123"))
        try:
            driver.verify_connectivity()
        finally:
            driver.close()

    wait_until("Neo4j", probe, timeout=timeout)


def wait_for_milvus(timeout: int, ports: StorePorts) -> None:
    from pymilvus import connections, utility

    alias = "memory_platform_smoke_wait"

    def probe() -> None:
        connections.connect(alias=alias, host="127.0.0.1", port=str(ports.milvus))
        try:
            utility.list_collections(using=alias)
        finally:
            connections.disconnect(alias)

    wait_until("Milvus", probe, timeout=timeout)


def wait_for_api(base_url: str, process: ApiProcess | None, timeout: int) -> dict[str, Any]:
    def probe() -> dict[str, Any]:
        if process and process.process.poll() is not None:
            raise RuntimeError(
                f"uvicorn exited with {process.process.returncode}; log tail:\n{read_log_tail(process.log_path)}"
            )
        return get_json(f"{base_url}/health", timeout=5)

    return wait_until("API", probe, timeout=timeout)


def read_log_tail(path: Path, chars: int = 4000) -> str:
    if not path.exists():
        return "<log not created>"
    text = path.read_text(encoding="utf-8", errors="replace")
    return text[-chars:]


def reset_sqlite_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(db_path) + suffix)
        if candidate.exists():
            candidate.unlink()


def build_api_env(db_path: Path, ports: StorePorts) -> dict[str, str]:
    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(ROOT / "src") + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
    env["PYTHONIOENCODING"] = "utf-8"
    env["MEMORY_DATABASE_URL"] = f"sqlite:///{db_path.resolve().as_posix()}"
    env["MEMORY_MULTI_STORE_ENABLED"] = "true"
    env["MEMORY_OBJECT_STORE_ENABLED"] = "true"
    env["MEMORY_GRAPH_STORE_ENABLED"] = "true"
    env["MEMORY_VECTOR_STORE_ENABLED"] = "true"
    env["MEMORY_MINIO_ENDPOINT"] = f"127.0.0.1:{ports.minio_api}"
    env["MEMORY_MINIO_ACCESS_KEY"] = "admin"
    env["MEMORY_MINIO_SECRET_KEY"] = "admin123456"
    env["MEMORY_MINIO_SECURE"] = "false"
    env["MEMORY_MINIO_BUCKET"] = "memory-platform"
    env["MEMORY_NEO4J_URI"] = f"bolt://127.0.0.1:{ports.neo4j_bolt}"
    env["MEMORY_NEO4J_USER"] = "neo4j"
    env["MEMORY_NEO4J_PASSWORD"] = "password123"
    env["MEMORY_MILVUS_HOST"] = "127.0.0.1"
    env["MEMORY_MILVUS_PORT"] = str(ports.milvus)
    env["MEMORY_MILVUS_COLLECTION"] = "memory_nodes"
    env["MEMORY_MILVUS_EVIDENCE_COLLECTION"] = "memory_evidence_chunks"
    return env


def start_api(db_path: Path, host: str, port: int, ports: StorePorts) -> ApiProcess:
    SMOKE_DIR.mkdir(parents=True, exist_ok=True)
    log_path = SMOKE_DIR / f"uvicorn-multistore-{port}.log"
    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "memory_platform.interface.api:app",
            "--host",
            host,
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env=build_api_env(db_path, ports),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return ApiProcess(process=process, log_path=log_path, log_file=log_file)


def stop_api(api: ApiProcess) -> None:
    if api.process.poll() is None:
        api.process.terminate()
        try:
            api.process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            api.process.kill()
            api.process.wait(timeout=10)
    api.log_file.close()


def get_json(url: str, *, timeout: int = 20) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(url: str, payload: dict[str, Any], *, timeout: int = 30) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {body}") from exc


def make_long_text(marker: str) -> str:
    sentence = (
        f"remember checkout budget planner marker {marker} prefers fast-path recall, "
        "keeps evidence in object storage, links graph entities, and needs vector chunks. "
    )
    return sentence + ("checkout budget planner evidence entity vector chunk detail " * 80)


def exercise_api(base_url: str) -> dict[str, Any]:
    run_id = uuid4().hex[:12]
    marker = f"multistore-{run_id}"
    tenant_id = f"tenant-{run_id}"
    user_id = f"user-{run_id}"
    scene = "generic_assistant"
    long_text = make_long_text(marker)

    extract = post_json(
        f"{base_url}/v1/memories/extract",
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "scene": scene,
            "source_event_id": f"extract-{run_id}",
            "trace_id": f"trace-extract-{run_id}",
            "content": long_text,
            "metadata": {"subject_type": "user", "subject_id": user_id, "scope": "private"},
        },
    )
    if not extract.get("nodes"):
        raise SmokeAssertionError("extract returned no nodes")

    chat = post_json(
        f"{base_url}/v1/chat",
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "scene": scene,
            "session_id": f"session-{run_id}",
            "trace_id": f"trace-chat-{run_id}",
            "message": long_text,
            "context": {"smoke_marker": marker},
            "policy": {"mode": "deep", "token_budget": 1600, "min_confidence": 0.2},
        },
    )
    if not chat.get("reply"):
        raise SmokeAssertionError("chat returned no reply")

    feedback = post_json(
        f"{base_url}/v1/memories/feedback",
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "scene": scene,
            "target_id": f"decision-{run_id}",
            "accepted": False,
            "score": 0.2,
            "comment": long_text,
            "trace_id": f"trace-feedback-{run_id}",
            "metadata": {"subject_type": "user", "subject_id": user_id, "scope": "private"},
        },
    )
    if not feedback.get("feedback_id"):
        raise SmokeAssertionError("feedback returned no feedback_id")

    recall = post_json(
        f"{base_url}/v1/memories/recall",
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "scene": scene,
            "query": f"checkout budget vector chunks marker {marker}",
            "trace_id": f"trace-recall-{run_id}",
            "policy": {"mode": "deep", "token_budget": 1600, "min_confidence": 0.2},
        },
    )
    if not recall.get("items"):
        raise SmokeAssertionError("recall returned no items")

    return {
        "run_id": run_id,
        "marker": marker,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "scene": scene,
        "long_text": long_text,
        "extract": extract,
        "chat": chat,
        "feedback": feedback,
        "recall": recall,
    }


def assert_health(base_url: str) -> dict[str, Any]:
    health = get_json(f"{base_url}/health", timeout=10)
    multi = health.get("multi_store") or {}
    stores = multi.get("stores") or {}
    errors = multi.get("projection_errors") or []
    required = ("minio", "neo4j", "milvus")
    for name in required:
        if not stores.get(name, {}).get("enabled"):
            raise SmokeAssertionError(f"{name} is not enabled in /health multi_store")
    if errors:
        raise SmokeAssertionError(f"projection_errors is not empty: {errors}")
    return health


def _json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    return json.loads(value)


def assert_sqlite_excerpts(db_path: Path, limit: int = EXCERPT_LIMIT) -> dict[str, int]:
    counts: dict[str, int] = {}
    with sqlite3.connect(db_path) as conn:
        checks = [
            ("memory_raw_events", "content", "select content from memory_raw_events"),
            ("chat_messages", "content", "select content from chat_messages"),
            ("memory_feedback", "comment", "select comment from memory_feedback where comment is not null"),
            ("memory_nodes", "content", "select content from memory_nodes"),
            ("memory_atoms", "content", "select content from memory_atoms"),
        ]
        for table, column, sql in checks:
            rows = [row[0] for row in conn.execute(sql).fetchall()]
            counts[f"{table}.{column}"] = len(rows)
            too_long = [len(value) for value in rows if value is not None and len(value) > limit]
            if too_long:
                raise SmokeAssertionError(f"{table}.{column} has values longer than {limit}: {too_long[:5]}")

        evidence_rows = conn.execute("select evidence_json from memory_nodes").fetchall()
        evidence_count = 0
        for (evidence_json,) in evidence_rows:
            for evidence in _json_loads(evidence_json, []):
                evidence_count += 1
                content = evidence.get("content") or ""
                if len(content) > limit:
                    raise SmokeAssertionError(f"memory_nodes.evidence_json[].content exceeds {limit}")
        counts["memory_nodes.evidence_json"] = evidence_count
    return counts


def collect_object_refs(db_path: Path) -> list[dict[str, str]]:
    refs: list[dict[str, str]] = []

    def add_ref(kind: str, ref: dict[str, Any] | None) -> None:
        if not isinstance(ref, dict):
            return
        object_uri = ref.get("object_uri")
        content_hash = ref.get("content_hash")
        if object_uri and content_hash:
            refs.append({"kind": kind, "object_uri": str(object_uri), "content_hash": str(content_hash)})

    with sqlite3.connect(db_path) as conn:
        for (metadata_json,) in conn.execute("select metadata_json from memory_raw_events").fetchall():
            object_refs = (_json_loads(metadata_json, {}) or {}).get("object_refs", {})
            add_ref("raw_event", object_refs.get("raw_event"))

        for evidence_json, metadata_json in conn.execute("select evidence_json, metadata_json from memory_nodes").fetchall():
            for evidence in _json_loads(evidence_json, []):
                add_ref(
                    "evidence",
                    {"object_uri": evidence.get("object_uri"), "content_hash": evidence.get("content_hash")},
                )
            object_refs = (_json_loads(metadata_json, {}) or {}).get("object_refs", {})
            add_ref("node_snapshot", object_refs.get("node_snapshot"))

        for (memory_context_json,) in conn.execute(
            "select memory_context_json from chat_messages where role = 'user'"
        ).fetchall():
            object_refs = (_json_loads(memory_context_json, {}) or {}).get("object_refs", {})
            add_ref("chat_message", object_refs.get("chat_message"))

        for (metadata_json,) in conn.execute("select metadata_json from memory_feedback").fetchall():
            object_refs = (_json_loads(metadata_json, {}) or {}).get("object_refs", {})
            add_ref("feedback_comment", object_refs.get("feedback_comment"))

    return refs


def assert_required_object_refs(refs: list[dict[str, str]]) -> None:
    required = {"raw_event", "evidence", "chat_message", "feedback_comment", "node_snapshot"}
    seen = {ref["kind"] for ref in refs}
    missing = sorted(required - seen)
    if missing:
        raise SmokeAssertionError(f"missing object refs for: {', '.join(missing)}")


def fetch_minio_json(client: Any, object_uri: str) -> dict[str, Any]:
    bucket, key = parse_minio_uri(object_uri)
    response = client.get_object(bucket, key)
    try:
        return json.loads(response.read().decode("utf-8"))
    finally:
        response.close()
        response.release_conn()


def assert_minio_objects(db_path: Path, long_text: str, ports: StorePorts) -> dict[str, int]:
    from minio import Minio

    expected_text = long_text.strip()
    refs = collect_object_refs(db_path)
    assert_required_object_refs(refs)
    client = Minio(f"127.0.0.1:{ports.minio_api}", access_key="admin", secret_key="admin123456", secure=False)
    by_kind: dict[str, int] = {}
    for ref in refs:
        payload = fetch_minio_json(client, ref["object_uri"])
        by_kind[ref["kind"]] = by_kind.get(ref["kind"], 0) + 1
        if payload.get("content_hash") != ref["content_hash"]:
            raise SmokeAssertionError(f"content_hash mismatch for {ref['object_uri']}")
        serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        if expected_text not in serialized:
            raise SmokeAssertionError(f"full long text missing from {ref['kind']} object {ref['object_uri']}")
    return by_kind


def assert_milvus(recall: dict[str, Any], ports: StorePorts) -> dict[str, int | bool]:
    from pymilvus import Collection, connections, utility

    alias = "memory_platform_smoke_assert"
    connections.connect(alias=alias, host="127.0.0.1", port=str(ports.milvus))
    try:
        collections_ok = utility.has_collection("memory_nodes", using=alias) and utility.has_collection(
            "memory_evidence_chunks", using=alias
        )
        if not collections_ok:
            raise SmokeAssertionError("required Milvus collections are missing")

        node_collection = Collection("memory_nodes", using=alias)
        evidence_collection = Collection("memory_evidence_chunks", using=alias)
        node_count = int(node_collection.num_entities)
        evidence_count = int(evidence_collection.num_entities)
        if node_count <= 0 or evidence_count <= 0:
            raise SmokeAssertionError("Milvus collections are empty")
    finally:
        connections.disconnect(alias)

    items = recall.get("items") or []
    milvus_items = [item for item in items if "milvus" in (item.get("source") or [])]
    chunk_items = [
        item
        for item in milvus_items
        if ((item.get("metadata") or {}).get("matched_chunks") or [])
    ]
    if not milvus_items:
        raise SmokeAssertionError("recall items do not include source=milvus")
    if not chunk_items:
        raise SmokeAssertionError("recall items do not include matched_chunks")

    return {
        "collections_ok": True,
        "node_count": node_count,
        "evidence_count": evidence_count,
        "milvus_items": len(milvus_items),
        "chunk_items": len(chunk_items),
    }


def assert_neo4j(tenant_id: str, user_id: str, ports: StorePorts) -> dict[str, int | bool]:
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(f"bolt://127.0.0.1:{ports.neo4j_bolt}", auth=("neo4j", "password123"))
    try:
        with driver.session() as session:
            row = session.run(
                """
MATCH (s:Subject {tenant_id: $tenant_id, subject_type: 'user', subject_id: $user_id})-[:HAS_MEMORY]->(m:Memory)
OPTIONAL MATCH (m)-[:EVIDENCED_BY]->(e:Evidence)
OPTIONAL MATCH (m)-[:MENTIONS]->(entity:Entity)
WITH collect(DISTINCT m) AS memories,
     [item IN collect(DISTINCT e) WHERE item IS NOT NULL] AS evidences,
     [item IN collect(DISTINCT entity) WHERE item IS NOT NULL] AS entities
RETURN size(memories) AS memories,
       size(evidences) AS evidences,
       all(ev IN evidences WHERE ev.object_uri IS NOT NULL AND ev.content_hash IS NOT NULL AND ev.excerpt IS NOT NULL) AS evidence_refs_ok,
       any(ev IN evidences WHERE ev.content IS NOT NULL) AS evidence_has_content,
       size(entities) AS entities
                """,
                tenant_id=tenant_id,
                user_id=user_id,
            ).single()
    finally:
        driver.close()

    if row is None:
        raise SmokeAssertionError("Neo4j query returned no row")
    result = row.data()
    if result["memories"] <= 0:
        raise SmokeAssertionError("Neo4j has no Subject -> Memory path")
    if result["evidences"] <= 0 or not result["evidence_refs_ok"]:
        raise SmokeAssertionError("Neo4j Evidence nodes are missing object_uri/content_hash/excerpt")
    if result["evidence_has_content"]:
        raise SmokeAssertionError("Neo4j Evidence nodes contain full content")
    if result["entities"] <= 0:
        raise SmokeAssertionError("Neo4j has no Memory -> Entity relation")
    return result


def run_smoke(args: argparse.Namespace) -> dict[str, bool]:
    policy = resolve_runtime_policy(cleanup=args.cleanup, keep=args.keep)
    ports = resolve_store_ports(args)
    compose_environment = compose_env(ports)
    db_path = args.db_path.resolve()
    base_url = args.api_url.rstrip("/") if args.api_url else f"http://{args.api_host}:{args.api_port}"
    api: ApiProcess | None = None
    result = {
        "minio_ok": False,
        "milvus_ok": False,
        "neo4j_ok": False,
        "sql_excerpts_ok": False,
        "recall_chunks_ok": False,
    }

    try:
        if args.start_infra:
            run_command(
                compose_command(args.compose_file, "up", "-d"),
                timeout=args.command_timeout,
                env=compose_environment,
            )

        wait_for_minio(args.timeout, ports)
        wait_for_neo4j(args.timeout, ports)
        wait_for_milvus(args.timeout, ports)

        if args.start_api:
            reset_sqlite_db(db_path)
            api = start_api(db_path, args.api_host, args.api_port, ports)

        wait_for_api(base_url, api, args.timeout)
        context = exercise_api(base_url)
        assert_health(base_url)

        sql_counts = assert_sqlite_excerpts(db_path)
        result["sql_excerpts_ok"] = True
        print(f"sqlite_checked={json.dumps(sql_counts, sort_keys=True)}", flush=True)

        minio_counts = assert_minio_objects(db_path, context["long_text"], ports)
        result["minio_ok"] = True
        print(f"minio_objects={json.dumps(minio_counts, sort_keys=True)}", flush=True)

        milvus_details = assert_milvus(context["recall"], ports)
        result["milvus_ok"] = True
        result["recall_chunks_ok"] = bool(milvus_details["chunk_items"])
        print(f"milvus_details={json.dumps(milvus_details, sort_keys=True)}", flush=True)

        neo4j_details = assert_neo4j(context["tenant_id"], context["user_id"], ports)
        result["neo4j_ok"] = True
        print(f"neo4j_details={json.dumps(neo4j_details, sort_keys=True)}", flush=True)

        return result
    finally:
        if api and policy.stop_api:
            stop_api(api)
        elif api:
            api.log_file.close()
        if args.start_infra and policy.cleanup_infra:
            run_command(compose_command(args.compose_file, "down"), timeout=args.command_timeout, env=compose_environment)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run real MinIO + Neo4j + Milvus smoke checks.")
    parser.add_argument("--start-infra", action="store_true", help="Run docker compose up -d before the smoke.")
    parser.add_argument("--start-api", action="store_true", help="Start uvicorn with real multistore env.")
    cleanup = parser.add_mutually_exclusive_group()
    cleanup.add_argument("--cleanup", action="store_true", help="Stop started API and run docker compose down.")
    cleanup.add_argument("--keep", action="store_true", help="Leave started API and Docker services running.")
    parser.add_argument("--api-host", default=DEFAULT_API_HOST)
    parser.add_argument("--api-port", type=int, default=DEFAULT_API_PORT)
    parser.add_argument("--api-url", default=None, help="Use an existing API instead of the default local URL.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--compose-file", type=Path, default=COMPOSE_FILE)
    parser.add_argument("--minio-port", type=int, default=9000, help="Host port for memory-minio API.")
    parser.add_argument("--minio-console-port", type=int, default=9001, help="Host port for memory-minio console.")
    parser.add_argument("--neo4j-http-port", type=int, default=7474, help="Host port for Neo4j Browser.")
    parser.add_argument("--neo4j-bolt-port", type=int, default=7687, help="Host port for Neo4j Bolt.")
    parser.add_argument("--milvus-port", type=int, default=19530, help="Host port for Milvus gRPC.")
    parser.add_argument(
        "--no-auto-ports",
        dest="auto_ports",
        action="store_false",
        help="Disable automatic fallback host ports when defaults are already in use.",
    )
    parser.set_defaults(auto_ports=True)
    parser.add_argument("--timeout", type=int, default=240, help="Readiness timeout in seconds per service.")
    parser.add_argument("--command-timeout", type=int, default=900, help="Timeout for docker compose commands.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = run_smoke(args)
    except Exception as exc:
        print(f"smoke_failed={type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1

    for key in ("minio_ok", "milvus_ok", "neo4j_ok", "sql_excerpts_ok", "recall_chunks_ok"):
        print(f"{key}={bool_text(result[key])}", flush=True)
    return 0 if all(result.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
