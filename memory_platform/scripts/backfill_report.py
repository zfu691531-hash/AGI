from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Iterable

EXCERPT_LIMIT = 500


def main() -> int:
    parser = argparse.ArgumentParser(description="Report legacy SQL content that should be externalized to object storage.")
    parser.add_argument("database", nargs="?", default="memory_platform.db", help="Path to the SQLite database.")
    parser.add_argument("--limit", type=int, default=50, help="Maximum findings to print per table.")
    parser.add_argument("--write", action="store_true", help="Reserved for a future migration mode; currently unsupported.")
    args = parser.parse_args()

    if args.write:
        raise SystemExit("--write is intentionally not implemented; this script is read-only.")

    database = Path(args.database)
    if not database.exists():
        raise SystemExit(f"database not found: {database}")

    with sqlite3.connect(database) as conn:
        findings = {
            "memory_raw_events": list(scan_text_table(conn, "memory_raw_events", "id", "content", args.limit)),
            "memory_atoms": list(scan_text_table(conn, "memory_atoms", "atom_id", "content", args.limit)),
            "memory_nodes": list(scan_text_table(conn, "memory_nodes", "node_id", "content", args.limit)),
            "chat_messages": list(scan_text_table(conn, "chat_messages", "message_id", "content", args.limit)),
            "memory_feedback": list(scan_text_table(conn, "memory_feedback", "feedback_id", "comment", args.limit)),
            "memory_node_evidence": list(scan_evidence_json(conn, args.limit)),
        }

    print(json.dumps({"database": str(database), "excerpt_limit": EXCERPT_LIMIT, "findings": findings}, ensure_ascii=False, indent=2))
    return 0


def scan_text_table(
    conn: sqlite3.Connection,
    table: str,
    id_column: str,
    content_column: str,
    limit: int,
) -> Iterable[dict]:
    if not table_exists(conn, table):
        return []
    sql = (
        f"select {id_column}, length({content_column}) from {table} "
        f"where {content_column} is not null and length({content_column}) > ? "
        f"order by length({content_column}) desc limit ?"
    )
    rows = conn.execute(sql, (EXCERPT_LIMIT, limit)).fetchall()
    return ({"id": row[0], "length": row[1], "recommendation": "externalize_full_content"} for row in rows)


def scan_evidence_json(conn: sqlite3.Connection, limit: int) -> Iterable[dict]:
    if not table_exists(conn, "memory_nodes"):
        return []
    findings = []
    rows = conn.execute("select node_id, evidence_json from memory_nodes where evidence_json is not null").fetchall()
    for node_id, raw_json in rows:
        try:
            evidence_items = json.loads(raw_json or "[]")
        except json.JSONDecodeError:
            findings.append({"node_id": node_id, "issue": "invalid_evidence_json"})
            continue
        for index, evidence in enumerate(evidence_items):
            content = str(evidence.get("content") or "")
            if len(content) > EXCERPT_LIMIT:
                findings.append(
                    {
                        "node_id": node_id,
                        "evidence_index": index,
                        "length": len(content),
                        "recommendation": "externalize_evidence_content",
                    }
                )
                if len(findings) >= limit:
                    return findings
    return findings


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("select 1 from sqlite_master where type = 'table' and name = ?", (table,)).fetchone()
    return row is not None


if __name__ == "__main__":
    raise SystemExit(main())
