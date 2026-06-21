from fastapi.testclient import TestClient

from memory_platform.interface.api import create_app


def test_education_document_chunk_metadata_controls_indexing(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'education_chunks.db'}")
    client = TestClient(app)

    response = client.post(
        "/v1/events/ingest",
        json={
            "tenant_id": "personal",
            "user_id": "me",
            "scene": "education",
            "source_event_id": "doc-a:chunk-a",
            "content": "Learning document chunk about RAG parent child retrieval and sliding overlap.",
            "metadata": {
                "category": "learning_document_chunk",
                "document_id": "doc_a",
                "chunk_id": "chunk_a",
                "chunk_type": "leaf",
                "section_title": "RAG",
                "layer": "F",
                "function": "knowledge_chunk",
                "scope": "private",
                "subject_type": "user",
                "subject_id": "me",
            },
        },
    )

    assert response.status_code == 200
    node = response.json()["nodes"][0]
    assert node["layer"] == "F"
    assert node["function"] == "knowledge_chunk"

    detail = client.get(f"/v1/memories/{node['memory_id']}").json()
    assert detail["normalized_key"] == "edu:knowledge:doc_a:chunk_a"
    assert detail["metadata"]["raw_metadata"]["chunk_type"] == "leaf"

    recall = client.post(
        "/v1/memories/recall",
        json={
            "tenant_id": "personal",
            "user_id": "me",
            "scene": "education",
            "query": "RAG parent child overlap",
            "policy": {"mode": "deep", "token_budget": 1200, "min_confidence": 0.2},
        },
    )

    assert recall.status_code == 200
    assert any(item["memory_id"] == node["memory_id"] for item in recall.json()["items"])
