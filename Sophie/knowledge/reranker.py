import os
from typing import Protocol


class KnowledgeReranker(Protocol):
    def score(self, query: str, passages: list[str]) -> list[float]: ...


class BGEReranker:
    """Optional local BGE cross-encoder, enabled only when a model is configured.

    Lazy loading keeps Sophie startup light and avoids an implicit multi-GB model
    download. Production can set SOPHIE_RAG_RERANKER_MODEL after benchmarking the
    chosen ModelScope/Hugging Face artifact on the target machine.
    """

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None

    def score(self, query: str, passages: list[str]) -> list[float]:
        if self._model is None:
            from FlagEmbedding import FlagReranker
            self._model = FlagReranker(self.model_name, use_fp16=False)
        values = self._model.compute_score([[query, passage] for passage in passages], normalize=True)
        if isinstance(values, (float, int)):
            return [float(values)]
        return [float(value) for value in values]


def configured_reranker() -> KnowledgeReranker | None:
    model_name = os.getenv("SOPHIE_RAG_RERANKER_MODEL", "").strip()
    return BGEReranker(model_name) if model_name else None
