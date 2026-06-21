import json
import sqlite3

from fastapi.testclient import TestClient

from memory_platform.domain.content_refs import build_object_ref
from memory_platform.domain.enums import MemoryLayer
from memory_platform.domain.models import Evidence, MemoryNode, utc_now
from memory_platform.infrastructure.multistore import MultiStoreSettings, Neo4jGraphStore
from memory_platform.interface.api import create_app


class FakeMultiStore:
    enabled = True

    def __init__(self) -> None:
        self.raw_events = []
        self.nodes = []

    def project_raw_event(self, event):
        self.raw_events.append(event)

    def project_node(self, node):
        self.nodes.append(node)

    def rebuild(self, nodes):
        self.nodes.extend(nodes)

    def search_vectors(self, query, candidates, limit):
        if not candidates:
            return []
        return [(candidates[0].node_id, 0.99)]

    def health(self):
        return {"enabled": True, "stores": {"fake": {"enabled": True}}}


class FakeObjectMultiStore:
    enabled = True

    def __init__(self) -> None:
        self.raw_event_objects = []
        self.evidence_objects = []
        self.node_snapshots = []
        self.evidence_chunks = []
        self.chat_objects = []
        self.feedback_comments = []
        self.nodes = []

    def put_raw_event_object(self, event):
        self.raw_event_objects.append(event.content)
        return build_object_ref(event.content, object_uri="minio://memory-platform/raw.json", key="raw.json")

    def put_evidence_object(self, node, evidence_id, content, metadata):
        self.evidence_objects.append(content)
        return build_object_ref(
            content,
            object_uri=f"minio://memory-platform/evidence/{evidence_id}.json",
            key=f"evidence/{evidence_id}.json",
        )

    def put_node_snapshot_object(self, node, full_content=None):
        self.node_snapshots.append(full_content if full_content is not None else node.content)
        return build_object_ref(
            full_content if full_content is not None else node.content,
            object_uri=f"minio://memory-platform/nodes/{node.node_id}.json",
            key=f"nodes/{node.node_id}.json",
        )

    def put_chat_message_object(
        self,
        tenant_id,
        user_id,
        session_id,
        message_id,
        role,
        content,
        scene,
        trace_id,
        metadata=None,
    ):
        self.chat_objects.append({"message_id": message_id, "role": role, "content": content})
        return build_object_ref(
            content,
            object_uri=f"minio://memory-platform/chat/{message_id}.json",
            key=f"chat/{message_id}.json",
        )

    def put_feedback_comment_object(self, tenant_id, user_id, scene, feedback_id, content, trace_id, metadata=None):
        self.feedback_comments.append({"feedback_id": feedback_id, "content": content})
        return build_object_ref(
            content,
            object_uri=f"minio://memory-platform/raw-events/feedback-{feedback_id}.json",
            key=f"raw-events/feedback-{feedback_id}.json",
        )

    def project_node(self, node):
        self.nodes.append(node)

    def project_evidence_chunk(self, node, evidence_id, content, ref):
        self.evidence_chunks.append(
            {
                "memory_id": node.node_id,
                "evidence_id": evidence_id,
                "content": content,
                "ref": ref,
            }
        )

    def search_vectors(self, query, candidates, limit):
        if not candidates:
            return []
        return [
            {
                "kind": "evidence_chunk",
                "memory_id": candidates[0].node_id,
                "score": 0.99,
                "chunk": {
                    "chunk_id": "chunk-1",
                    "evidence_id": "evidence-1",
                    "object_uri": "minio://memory-platform/evidence/evidence-1.json",
                    "content_hash": "hash-1",
                    "excerpt": "remember that checkout prefers fast path",
                    "score": 0.99,
                },
            }
        ]

    def projection_error_count(self):
        return 0

    def health(self):
        return {"enabled": True, "stores": {"fake": {"enabled": True}}}


class FailingObjectMultiStore(FakeObjectMultiStore):
    def __init__(self) -> None:
        super().__init__()
        self.errors = 0

    def put_raw_event_object(self, event):
        self.errors += 1
        return build_object_ref(event.content)

    def projection_error_count(self):
        return self.errors

    def health(self):
        return {
            "enabled": True,
            "stores": {"minio": {"enabled": True, "errors": self.errors, "last_error": "boom"}},
            "projection_errors": ["minio: boom"],
        }


def test_extract_projects_to_multistore_after_sql_commit(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'memory.db'}")
    fake = FakeMultiStore()
    app.state.container.multi_store = fake
    client = TestClient(app)

    response = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "source_event_id": "source-1",
            "content": "remember that checkout prefers fast path",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert "MemoryMultiStoreProjectionUpdated" in body["events"]
    assert len(fake.raw_events) == 1
    assert len(fake.nodes) == len(body["nodes"])


def test_recall_uses_multistore_vector_hits_when_available(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'memory.db'}")
    fake = FakeMultiStore()
    app.state.container.multi_store = fake
    client = TestClient(app)

    client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "source_event_id": "source-1",
            "content": "remember that checkout prefers fast path",
        },
    )
    response = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "query": "checkout path",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["items"]
    assert "milvus" in body["items"][0]["source"]


def test_long_text_extract_stores_excerpts_in_sql_and_full_text_in_object_store(tmp_path):
    db_path = tmp_path / "memory.db"
    app = create_app(f"sqlite:///{db_path}")
    fake = FakeObjectMultiStore()
    app.state.container.multi_store = fake
    client = TestClient(app)
    long_text = "remember that checkout prefers fast path " + ("full-text-detail " * 80)

    response = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "source_event_id": "long-source-1",
            "content": long_text,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert fake.raw_event_objects == [long_text]
    assert fake.evidence_objects and fake.evidence_objects[0] == long_text.strip()
    assert fake.node_snapshots and fake.node_snapshots[0] == long_text.strip()
    assert fake.evidence_chunks and fake.evidence_chunks[0]["content"] == long_text.strip()
    node_metadata = body["nodes"][0]["metadata"]
    assert node_metadata["object_refs"]["raw_event"]["object_uri"]
    assert node_metadata["object_refs"]["node_snapshot"]["object_uri"]
    assert node_metadata["object_refs"]["evidence"][0]["object_uri"]

    with sqlite3.connect(db_path) as conn:
        raw_content, raw_metadata = conn.execute(
            "select content, metadata_json from memory_raw_events where source_event_id = ?",
            ("long-source-1",),
        ).fetchone()
        node_content, evidence_json = conn.execute("select content, evidence_json from memory_nodes").fetchone()
        atom_content = conn.execute("select content from memory_atoms").fetchone()[0]

    assert len(raw_content) == 500
    assert len(node_content) == 500
    assert len(atom_content) == 500
    assert json.loads(raw_metadata)["object_refs"]["raw_event"]["content_hash"]
    evidence = json.loads(evidence_json)[0]
    assert len(evidence["content"]) == 500
    assert evidence["object_uri"]
    assert evidence["content_hash"]
    assert evidence["content_excerpt"] == evidence["content"]


def test_recall_returns_matched_evidence_chunks(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'memory.db'}")
    fake = FakeObjectMultiStore()
    app.state.container.multi_store = fake
    client = TestClient(app)

    client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "source_event_id": "source-1",
            "content": "remember that checkout prefers fast path",
        },
    )
    response = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "query": "checkout fast path",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert "milvus" in item["source"]
    assert item["metadata"]["object_uri"]
    assert item["metadata"]["content_hash"]
    assert item["metadata"]["matched_chunks"][0]["chunk_id"] == "chunk-1"


def test_object_store_failure_keeps_sql_write_and_reports_degradation(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'memory.db'}")
    fake = FailingObjectMultiStore()
    app.state.container.multi_store = fake
    client = TestClient(app)

    response = client.post(
        "/v1/memories/extract",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "source_event_id": "source-1",
            "content": "remember that checkout prefers fast path",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["nodes"]
    assert "MemoryMultiStoreProjectionDegraded" in body["events"]
    assert body["nodes"][0]["metadata"]["projection_status"] == "compensating"
    assert body["nodes"][0]["metadata"]["projection_degraded"] is True
    health = client.get("/health").json()
    assert health["multi_store"]["stores"]["minio"]["errors"] == 1


def test_long_chat_message_stores_excerpt_in_sql_and_full_text_object(tmp_path):
    db_path = tmp_path / "chat.db"
    app = create_app(f"sqlite:///{db_path}")
    fake = FakeObjectMultiStore()
    app.state.container.multi_store = fake
    client = TestClient(app)
    long_message = "remember my checkout workflow " + ("chat-detail " * 80)

    response = client.post(
        "/v1/chat",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "session_id": "session-1",
            "message": long_message,
            "policy": {"mode": "light"},
        },
    )

    assert response.status_code == 200
    assert any(item["role"] == "user" and item["content"] == long_message for item in fake.chat_objects)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "select content, memory_context_json from chat_messages where role = 'user'"
        ).fetchone()
    assert len(row[0]) == 500
    assert json.loads(row[1])["object_refs"]["chat_message"]["object_uri"]


def test_long_feedback_comment_stores_excerpt_in_sql_and_full_text_object(tmp_path):
    db_path = tmp_path / "feedback.db"
    app = create_app(f"sqlite:///{db_path}")
    fake = FakeObjectMultiStore()
    app.state.container.multi_store = fake
    client = TestClient(app)
    long_comment = "user rejected the recommendation " + ("feedback-detail " * 80)

    response = client.post(
        "/v1/memories/feedback",
        json={
            "tenant_id": "demo",
            "user_id": "user-1",
            "scene": "generic_assistant",
            "target_id": "decision-1",
            "accepted": False,
            "score": 0.2,
            "comment": long_comment,
        },
    )

    assert response.status_code == 200
    assert fake.feedback_comments and fake.feedback_comments[0]["content"] == long_comment
    with sqlite3.connect(db_path) as conn:
        comment, metadata_json = conn.execute("select comment, metadata_json from memory_feedback").fetchone()
    assert len(comment) == 500
    assert json.loads(metadata_json)["object_refs"]["feedback_comment"]["object_uri"]


def test_neo4j_evidence_params_exclude_full_content_and_include_entities():
    settings = MultiStoreSettings(enabled=True, graph_store_enabled=True)
    store = Neo4jGraphStore(settings)
    driver = _FakeNeo4jDriver()
    store._driver = driver
    store._constraints_ready = True
    node = MemoryNode(
        node_id="node-1",
        tenant_id="demo",
        user_id="user-1",
        scene="generic_assistant",
        layer=MemoryLayer.FACT,
        title="fact",
        content="short canonical memory",
        confidence=0.8,
        activation=0.5,
        normalized_key="key",
        updated_at=utc_now(),
        evidence=[
            Evidence(
                atom_id="atom-1",
                source_event_id="source-1",
                content="short excerpt",
                confidence=0.7,
                object_uri="minio://memory-platform/evidence/source-1:atom-1.json",
                content_hash="hash-1",
                content_excerpt="short excerpt",
            )
        ],
        metadata={"entities": [{"name": "checkout", "type": "term", "role": "mentioned"}]},
    )

    store.upsert_node(node)

    params = driver.sessions[0].runs[0]["params"]
    assert "content" not in params["evidence"][0]
    assert params["evidence"][0]["excerpt"] == "short excerpt"
    assert params["evidence"][0]["object_uri"].startswith("minio://")
    assert params["entities"] == [{"name": "checkout", "type": "term", "role": "mentioned"}]


class _FakeNeo4jDriver:
    def __init__(self):
        self.sessions = []

    def session(self):
        session = _FakeNeo4jSession()
        self.sessions.append(session)
        return session


class _FakeNeo4jSession:
    def __init__(self):
        self.runs = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def run(self, statement, **params):
        self.runs.append({"statement": statement, "params": params})
        return _FakeNeo4jResult()


class _FakeNeo4jResult:
    def consume(self):
        return None
