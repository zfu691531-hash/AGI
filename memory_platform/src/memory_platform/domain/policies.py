from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from datetime import datetime, timezone
from typing import Iterable

from memory_platform.domain.enums import LogicalPolarity, MemoryLayer, MemoryModality
from memory_platform.domain.models import MemoryAtom, MemoryNode


def clamp(value: float, low: float = 0.01, high: float = 0.99) -> float:
    return max(low, min(high, value))


DENY_EVIDENCE_MULTIPLIER = 2.2
NORMALIZED_KEY_SEMANTIC_LIMIT = 48


class ConfidencePolicy:
    def evidence_weight(self, atom: MemoryAtom) -> float:
        weight = 0.42
        if MemoryModality.OBJECTIVE_FACT in atom.modalities:
            weight += 0.12
        if MemoryModality.SUBJECTIVE_OPINION in atom.modalities:
            weight -= 0.04
        if atom.logical_polarity == LogicalPolarity.UNCERTAIN:
            weight -= 0.16
        if atom.emotion and atom.emotion.arousal in {"excited", "angry"}:
            weight -= 0.10
        if atom.source_type.value in {"sensor_event", "tool_result"}:
            weight += 0.18
        return clamp(weight, 0.08, 0.8)

    def update(self, old_confidence: float, atom: MemoryAtom, supports: bool = True) -> float:
        old = clamp(old_confidence)
        old_logit = math.log(old / (1 - old))
        delta = self.evidence_weight(atom)
        if not supports:
            multiplier = DENY_EVIDENCE_MULTIPLIER if atom.logical_polarity == LogicalPolarity.DENY else 1.0
            delta = -min(0.95, delta * multiplier)
        return clamp(1 / (1 + math.exp(-(old_logit + delta))), 0.02, 0.98)


class MemoryMergePolicy:
    def normalized_key(self, atom: MemoryAtom, layer: MemoryLayer) -> str:
        entity_part = "|".join(sorted({entity.name.lower() for entity in atom.entities[:4]}))
        compact = re.sub(r"\s+", "", atom.content.lower())
        compact = re.sub(r"[，。！？,.!?;；:：\"'“”‘’（）()\[\]{}]", "", compact)
        compact = compact[:80]
        raw = f"{layer.value}:{entity_part}:{compact}"
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
        semantic_source = entity_part or compact or "memory"
        semantic = self._semantic_slug(semantic_source)
        return f"mem:{layer.value}:{semantic}:{digest}"

    def _semantic_slug(self, text: str) -> str:
        slug = re.sub(r"[^\w\u4e00-\u9fff]+", "_", text.lower()).strip("_")
        slug = re.sub(r"_+", "_", slug)
        return (slug or "memory")[:NORMALIZED_KEY_SEMANTIC_LIMIT]

    def node_title(self, atom: MemoryAtom, layer: MemoryLayer) -> str:
        if atom.entities:
            prefix = " / ".join(entity.name for entity in atom.entities[:2])
        else:
            prefix = layer.value
        short = atom.content.strip().replace("\n", " ")[:36]
        return f"{prefix}: {short}" if short else prefix


class MemoryStateGate:
    def decide(self, requested_mode: str, query: str, context: dict) -> str:
        risk_level = str(context.get("risk_level", "normal")).lower()
        if risk_level in {"p0", "p1", "critical", "emergency"}:
            return "interrupt"
        if requested_mode in {"light", "deep", "interrupt"}:
            return requested_mode
        if context.get("has_multi_intent") or context.get("has_conflict"):
            return "deep"
        if int(context.get("consecutive_failure_count", 0) or 0) >= 2:
            return "deep"
        deep_markers = ("为什么", "以前", "总是", "复盘", "规划", "冲突", "长期", "again", "history")
        if len(query) > 80 or any(marker in query for marker in deep_markers):
            return "deep"
        return "light"


class RecallScorer:
    def text_terms(self, text: str) -> set[str]:
        lowered = text.lower()
        words = set(re.findall(r"[a-z0-9_]+", lowered))
        cjk = re.findall(r"[\u4e00-\u9fff]", text)
        words.update(cjk)
        words.update("".join(pair) for pair in zip(cjk, cjk[1:]))
        return {term for term in words if term}

    def lexical_score(self, query: str, text: str) -> float:
        q_terms = self.text_terms(query)
        t_terms = self.text_terms(text)
        if not q_terms or not t_terms:
            return 0.0
        overlap = len(q_terms & t_terms)
        containment = 1.0 if query.strip() and query.strip() in text else 0.0
        return min(1.0, overlap / max(3, len(q_terms)) + containment * 0.25)

    def recency_score(self, updated_at: datetime) -> float:
        now = datetime.now(timezone.utc)
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (now - updated_at).total_seconds() / 86400)
        return 1 / (1 + age_days / 14)

    def final_score(self, query: str, node: MemoryNode, semantic_score: float = 0.0) -> float:
        lexical = self.lexical_score(query, f"{node.title}\n{node.content}\n{node.summary or ''}")
        recency = self.recency_score(node.updated_at)
        return (
            0.36 * semantic_score
            + 0.26 * lexical
            + 0.14 * recency
            + 0.14 * node.confidence
            + 0.10 * node.activation
        )


def rrf_fusion(result_lists: Iterable[list[str]], k: int = 60) -> list[tuple[str, float]]:
    scores: dict[str, float] = defaultdict(float)
    for results in result_lists:
        for rank, node_id in enumerate(results):
            scores[node_id] += 1 / (k + rank + 1)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)
