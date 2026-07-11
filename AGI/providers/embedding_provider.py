from typing import List

from AGI.config import agi_settings
from Base.Ai.llms.qwenLlm import create_qwen_llm


class QwenEmbeddingProvider:
    def __init__(self):
        self.llm = create_qwen_llm()

    def embed(self, text: str) -> List[float]:
        vectors = self.llm.embedding(text=text, dimensions=agi_settings.embedding_dim)
        if vectors and isinstance(vectors[0], list):
            return vectors[0]
        return vectors or []
