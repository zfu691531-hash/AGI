from fastapi.testclient import TestClient

from personal_assistant_gateway.interface import api
from personal_assistant_gateway.interface.api import GatewayConfig, create_app


def _client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "_ingest_memory", lambda *args, **kwargs: "succeeded")
    monkeypatch.setattr(
        api,
        "_recall_memory",
        lambda *args, **kwargs: {"status": "empty", "mode": "light", "items": [], "fallback_used": True},
    )
    config = GatewayConfig(
        memory_base_url="http://127.0.0.1:9",
        commerce_base_url="http://127.0.0.1:9",
        preferences_path=tmp_path / "preferences.json",
        profile_path=tmp_path / "profile.json",
    )
    return TestClient(create_app(config))


def test_learning_document_ingest_builds_hierarchical_rag_chunks(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    repeated = "RAG parent child index sliding overlap retrieval evidence. " * 45
    content = "\n\n".join(
        [
            "# RAG Basics",
            repeated,
            "## Chunking",
            "Use headings, summary chunks, child chunks, and neighboring windows. " * 30,
        ]
    )

    response = client.post(
        "/v1/learning/documents",
        json={
            "file_name": "rag-notes.md",
            "mime_type": "text/markdown",
            "content": content,
            "chunk_size": 420,
            "overlap": 80,
        },
    )

    assert response.status_code == 200
    body = response.json()
    document = body["document"]
    chunks = body["chunks"]
    assert document["parser"] == "text"
    assert document["chunk_count"] == len(chunks)
    assert document["knowledge_count"] == len(chunks)
    assert document["rag_strategy"]["indexing"] == [
        "parent_child",
        "prev_next_neighbors",
        "metadata_filters",
        "memory_vector_projection",
    ]

    chunk_types = {chunk["chunk_type"] for chunk in chunks}
    assert {"document_summary", "section_summary", "leaf"} <= chunk_types
    leaf_chunks = [chunk for chunk in chunks if chunk["chunk_type"] == "leaf"]
    assert leaf_chunks
    assert all(chunk["parent_id"] for chunk in leaf_chunks)
    assert any(chunk.get("prev_chunk_id") or chunk.get("next_chunk_id") for chunk in leaf_chunks)

    search = client.post(
        "/v1/learning/knowledge/search",
        json={"query": "parent child sliding overlap", "top_k": 4, "include_neighbors": True},
    )
    assert search.status_code == 200
    hits = search.json()["items"]
    assert hits
    assert hits[0]["metadata"]["chunk_type"] in {"leaf", "section_summary", "document_summary"}


def test_learning_document_ingest_normalizes_csv_tables(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)

    response = client.post(
        "/v1/learning/documents",
        json={
            "file_name": "concepts.csv",
            "mime_type": "text/csv",
            "content": "topic,detail\nRAG,sliding overlap\nIndex,parent child\n",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document"]["parser"] == "table:delimited"
    assert any("字段：topic | detail" in chunk["content"] for chunk in body["chunks"])


def test_learning_document_upload_accepts_raw_file(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)

    response = client.post(
        "/v1/learning/documents/upload",
        files={"file": ("raw-concepts.csv", b"topic,detail\nRAG,parent child index\n", "text/csv")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["document"]["file_name"] == "raw-concepts.csv"
    assert body["document"]["parser"] == "table:delimited"
    assert body["memory_projection"]["status"] == "succeeded"
