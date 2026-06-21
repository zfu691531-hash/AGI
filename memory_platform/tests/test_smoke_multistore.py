import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

import pytest


def load_smoke_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "smoke_multistore.py"
    spec = importlib.util.spec_from_file_location("smoke_multistore", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


smoke = load_smoke_module()


def create_smoke_tables(db_path: Path) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute("create table memory_raw_events(content text)")
        conn.execute("create table chat_messages(content text)")
        conn.execute("create table memory_feedback(comment text)")
        conn.execute("create table memory_nodes(content text, evidence_json text)")
        conn.execute("create table memory_atoms(content text)")


def test_parse_minio_uri_extracts_bucket_and_key():
    assert smoke.parse_minio_uri("minio://memory-platform/raw-events/a.json") == (
        "memory-platform",
        "raw-events/a.json",
    )


@pytest.mark.parametrize("uri", ["http://memory-platform/a.json", "minio://bucket", "minio:///key"])
def test_parse_minio_uri_rejects_invalid_values(uri):
    with pytest.raises(ValueError):
        smoke.parse_minio_uri(uri)


def test_assert_sqlite_excerpts_accepts_500_char_values(tmp_path):
    db_path = tmp_path / "smoke.db"
    create_smoke_tables(db_path)
    excerpt = "x" * 500
    with sqlite3.connect(db_path) as conn:
        conn.execute("insert into memory_raw_events values (?)", (excerpt,))
        conn.execute("insert into chat_messages values (?)", (excerpt,))
        conn.execute("insert into memory_feedback values (?)", (excerpt,))
        conn.execute(
            "insert into memory_nodes values (?, ?)",
            (excerpt, json.dumps([{"content": excerpt}])),
        )
        conn.execute("insert into memory_atoms values (?)", (excerpt,))

    counts = smoke.assert_sqlite_excerpts(db_path)

    assert counts["memory_raw_events.content"] == 1
    assert counts["memory_nodes.evidence_json"] == 1


def test_assert_sqlite_excerpts_rejects_values_over_500(tmp_path):
    db_path = tmp_path / "smoke.db"
    create_smoke_tables(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("insert into memory_raw_events values (?)", ("x" * 501,))

    with pytest.raises(smoke.SmokeAssertionError):
        smoke.assert_sqlite_excerpts(db_path)


def test_cleanup_and_keep_policy_are_mutually_exclusive():
    assert smoke.resolve_runtime_policy(cleanup=True, keep=False) == smoke.RuntimePolicy(
        stop_api=True,
        cleanup_infra=True,
    )
    assert smoke.resolve_runtime_policy(cleanup=False, keep=True) == smoke.RuntimePolicy(
        stop_api=False,
        cleanup_infra=False,
    )
    assert smoke.resolve_runtime_policy(cleanup=False, keep=False) == smoke.RuntimePolicy(
        stop_api=True,
        cleanup_infra=False,
    )
    with pytest.raises(ValueError):
        smoke.resolve_runtime_policy(cleanup=True, keep=True)
