import json
import os
from typing import Protocol, Sequence
from urllib import error, request

from AGI.config import agi_settings
from Base.Ai.llms.qwenLlm import create_qwen_llm


class EmbeddingProvider(Protocol):
    def embed(self, text: str) -> list[float]: ...

    def embed_many(self, texts: Sequence[str]) -> list[list[float]]: ...


def _validated(vectors: Sequence[Sequence[float]], expected: int) -> list[list[float]]:
    result = [[float(value) for value in vector] for vector in vectors]
    if len(result) != expected:
        raise RuntimeError("embedding_result_count_mismatch")
    if any(len(vector) != agi_settings.embedding_dim for vector in result):
        raise RuntimeError("embedding_dimension_mismatch")
    return result


class QwenEmbeddingProvider:
    def __init__(self, model: str = ""):
        self.llm = create_qwen_llm()
        self.model = model.strip()

    def embed(self, text: str) -> list[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        values = list(texts)
        if not values:
            return []
        kwargs = {"embedding_model_name": self.model} if self.model else {}
        vectors = self.llm.embedding(text=values, dimensions=agi_settings.embedding_dim, **kwargs)
        if vectors and not isinstance(vectors[0], list):
            vectors = [vectors]
        return _validated(vectors or [], len(values))


class OllamaEmbeddingProvider:
    """Local OpenAI-independent embeddings through Ollama's batch API."""

    def __init__(
        self,
        model: str = "bge-m3",
        base_url: str = "http://127.0.0.1:11434",
        timeout_seconds: float = 120.0,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def embed(self, text: str) -> list[float]:
        return self.embed_many([text])[0]

    def embed_many(self, texts: Sequence[str]) -> list[list[float]]:
        values = list(texts)
        if not values:
            return []
        payload = json.dumps({
            "model": self.model,
            "input": values,
            "truncate": True,
            "keep_alive": "10m",
        }).encode("utf-8")
        http_request = request.Request(
            f"{self.base_url}/api/embed",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(http_request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError("embedding_service_unavailable") from exc
        return _validated(body.get("embeddings") or [], len(values))


def configured_embedding_provider(
    provider: str | None = None,
    *,
    model: str | None = None,
    ollama_url: str | None = None,
    timeout_seconds: float | None = None,
) -> EmbeddingProvider:
    provider = (provider or os.getenv("SOPHIE_RAG_EMBEDDING_PROVIDER", "qwen")).strip().lower()
    if provider == "qwen":
        return QwenEmbeddingProvider(model=model or os.getenv("SOPHIE_RAG_EMBEDDING_MODEL", ""))
    if provider == "ollama":
        return OllamaEmbeddingProvider(
            model=(model or os.getenv("SOPHIE_RAG_EMBEDDING_MODEL", "bge-m3")).strip() or "bge-m3",
            base_url=(ollama_url or os.getenv("SOPHIE_RAG_OLLAMA_URL", "http://127.0.0.1:11434")).strip(),
            timeout_seconds=timeout_seconds or float(os.getenv("SOPHIE_RAG_EMBEDDING_TIMEOUT_SECONDS", "120")),
        )
    raise ValueError(f"unsupported_embedding_provider:{provider}")


def embed_in_batches(
    provider: EmbeddingProvider,
    texts: Sequence[str],
    batch_size: int | None = None,
) -> list[list[float]]:
    values = list(texts)
    if not values:
        return []
    size = batch_size or int(os.getenv("SOPHIE_RAG_EMBEDDING_BATCH_SIZE", "16"))
    if size < 1:
        raise ValueError("embedding_batch_size_must_be_positive")
    embed_many = getattr(provider, "embed_many", None)
    if not callable(embed_many):
        return _validated([provider.embed(text) for text in values], len(values))
    vectors: list[list[float]] = []
    for offset in range(0, len(values), size):
        batch = values[offset:offset + size]
        vectors.extend(_validated(embed_many(batch), len(batch)))
    return vectors
