import logging
import math
from typing import Dict, List, Optional, Tuple

from AGI.skills.core.base import SkillContext
from AGI.skills.core.registry import SkillRegistry

logger = logging.getLogger(__name__)


class SkillRouter:
    EXPLICIT_ONLINE_TOKENS = (
        "联网",
        "检索",
        "搜索",
        "新闻",
        "资讯",
        "热点",
        "头条",
        "最新",
        "今日",
        "今天",
        "网页",
        "网址",
        "url",
        "http://",
        "https://",
    )

    def __init__(self, registry: SkillRegistry, max_skills: int = 3):
        self.registry = registry
        self.max_skills = max_skills

    def route(self, user_input: str, enabled: bool = True, context: Optional[SkillContext] = None) -> List[str]:
        if not enabled:
            return []

        text = (user_input or "").lower()
        selected: List[str] = []
        for skill in self.registry.enabled():
            keywords = getattr(skill, "trigger_keywords", ())
            if not any(keyword.lower() in text for keyword in keywords):
                continue
            if getattr(skill, "requires_online", False) and context and not context.is_online_search:
                if not self._has_explicit_online_intent(text):
                    continue
            selected.append(getattr(skill, "name"))
            if len(selected) >= self.max_skills:
                break
        return selected

    @classmethod
    def _has_explicit_online_intent(cls, text: str) -> bool:
        return any(token in text for token in cls.EXPLICIT_ONLINE_TOKENS)


class EmbeddingSkillRouter(SkillRouter):
    """关键词快通道 + embedding 兜底的路由器。

    - 快通道：trigger_keywords 命中即选，0 延迟，高精度。
    - 慢通道：快通道无命中时，用 embedding 余弦相似度兜底，阈值过滤。
    """

    def __init__(
        self,
        registry: SkillRegistry,
        embedding_provider,
        threshold: float = 0.55,
        max_skills: int = 3,
    ):
        super().__init__(registry, max_skills=max_skills)
        self.embedding_provider = embedding_provider
        self.threshold = threshold
        self._skill_vectors: Dict[str, List[float]] = {}
        self._embed_skills()

    def _embed_skills(self) -> None:
        for skill in self.registry.enabled():
            name = getattr(skill, "name", "")
            text = getattr(skill, "embedding_text", "") or self._default_embedding_text(skill)
            if not text:
                continue
            try:
                vec = self.embedding_provider.embed(text)
                if vec:
                    self._skill_vectors[name] = vec
            except Exception as exc:
                logger.warning("AGI skill embedding failed for %s: %s", name, exc)

    @staticmethod
    def _default_embedding_text(skill) -> str:
        name = getattr(skill, "name", "")
        display = getattr(skill, "display_name", "")
        desc = getattr(skill, "description", "")
        keywords = " ".join(getattr(skill, "trigger_keywords", ()))
        return " ".join(filter(None, [name, display, desc, keywords]))

    def route(self, user_input: str, enabled: bool = True, context: Optional[SkillContext] = None) -> List[str]:
        if not enabled:
            return []

        text = (user_input or "").lower()
        fast_hits: List[str] = []
        for skill in self.registry.enabled():
            keywords = getattr(skill, "trigger_keywords", ())
            if not keywords:
                continue
            if not any(keyword.lower() in text for keyword in keywords):
                continue
            if getattr(skill, "requires_online", False) and context and not context.is_online_search:
                if not self._has_explicit_online_intent(text):
                    continue
            fast_hits.append(getattr(skill, "name"))
        if fast_hits:
            return fast_hits[: self.max_skills]

        return self._route_by_embedding(user_input, context)

    def _route_by_embedding(self, user_input: str, context: Optional[SkillContext]) -> List[str]:
        if not self._skill_vectors or not (user_input or "").strip():
            return []
        try:
            user_vec = self.embedding_provider.embed(user_input)
        except Exception as exc:
            logger.warning("AGI user input embedding failed: %s", exc)
            return []
        if not user_vec:
            return []

        scored: List[Tuple[str, float]] = []
        for name, vec in self._skill_vectors.items():
            score = self._cosine(user_vec, vec)
            if score >= self.threshold:
                scored.append((name, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        selected = [name for name, _ in scored[: self.max_skills]]

        if context and selected:
            filtered: List[str] = []
            lowered = (user_input or "").lower()
            for name in selected:
                skill = self.registry.get(name)
                if (
                    skill
                    and getattr(skill, "requires_online", False)
                    and not context.is_online_search
                    and not self._has_explicit_online_intent(lowered)
                ):
                    continue
                filtered.append(name)
            return filtered
        return selected

    @staticmethod
    def _cosine(a: List[float], b: List[float]) -> float:
        if not a or not b or len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)
