import json

import pytest

from AGI.providers.embedding_provider import OllamaEmbeddingProvider, embed_in_batches


class BatchProvider:
    def __init__(self):
        self.batch_sizes = []

    def embed_many(self, texts):
        self.batch_sizes.append(len(texts))
        return [[float(index)] * 1024 for index, _ in enumerate(texts)]


def test_embed_in_batches_preserves_order_and_batch_boundaries():
    provider = BatchProvider()
    vectors = embed_in_batches(provider, ["a", "b", "c", "d", "e"], batch_size=2)
    assert provider.batch_sizes == [2, 2, 1]
    assert len(vectors) == 5
    assert all(len(vector) == 1024 for vector in vectors)


def test_embed_in_batches_rejects_wrong_dimension():
    class WrongDimension:
        def embed_many(self, texts):
            return [[0.0] * 3 for _ in texts]

    with pytest.raises(RuntimeError, match="embedding_dimension_mismatch"):
        embed_in_batches(WrongDimension(), ["a"], batch_size=1)


def test_ollama_provider_uses_batch_embed_api(monkeypatch):
    observed = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return json.dumps({"embeddings": [[0.0] * 1024, [1.0] * 1024]}).encode()

    def fake_urlopen(http_request, timeout):
        observed["url"] = http_request.full_url
        observed["payload"] = json.loads(http_request.data)
        observed["timeout"] = timeout
        return Response()

    monkeypatch.setattr("AGI.providers.embedding_provider.request.urlopen", fake_urlopen)
    vectors = OllamaEmbeddingProvider(model="bge-m3", timeout_seconds=7).embed_many(["甲", "乙"])
    assert observed == {
        "url": "http://127.0.0.1:11434/api/embed",
        "payload": {"model": "bge-m3", "input": ["甲", "乙"], "truncate": True, "keep_alive": "10m"},
        "timeout": 7,
    }
    assert len(vectors) == 2
