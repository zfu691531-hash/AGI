"""Explainable, scope-agnostic cognitive-memory recall primitives.

The module intentionally does not access a database.  Callers must first apply
their authoritative user/agent/grant filter and pass only permitted candidates
and synapses.  A second permission predicate is nevertheless required during
graph expansion so a stale edge can never widen the caller's scope.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence


MEMORY_TYPES = {"working", "episodic", "semantic", "preference", "procedural", "dream"}
SYNAPSE_TYPES = {
    "supports", "contradicts", "supersedes", "causes", "precedes",
    "abstracts", "procedure_result", "coactivated",
}
_STOP_TERMS = {
    "用户", "什么", "怎么", "如何", "应该", "是否", "的是", "这个", "那个",
    "之前", "现在", "目前", "请问", "告诉", "可以", "问题", "相关",
}


def _terms(text: str) -> set[str]:
    """Tokenize Latin text and overlapping Chinese bigrams without a dependency."""
    text = text.lower()
    result = set(re.findall(r"[a-z0-9_.-]{2,}", text))
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        result.add(run)
        result.update(run[index:index + 2] for index in range(max(0, len(run) - 1)))
    return {item for item in result if item and item not in _STOP_TERMS}


def _tuple_strings(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value.strip()[:120],) if value.strip() else ()
    if isinstance(value, (list, tuple, set)):
        return tuple(str(item).strip()[:120] for item in list(value)[:20] if str(item).strip())
    return ()


@dataclass(frozen=True)
class QueryAnchor:
    query: str
    intent: str
    entities: tuple[str, ...] = ()
    relations: tuple[str, ...] = ()
    time: str | None = None
    goal: str | None = None
    memory_types: tuple[str, ...] = ()
    multi_hop: bool = False
    parser: str = "deterministic"

    def searchable_terms(self) -> set[str]:
        return _terms(" ".join((self.query, *self.entities, *self.relations, self.goal or "")))


class AnchorEnhancer(Protocol):
    def __call__(self, query: str) -> Mapping[str, Any] | str: ...


class QueryAnchorParser:
    """Model-enhanceable parser with a complete deterministic fallback."""

    _relation_words = (
        "偏好", "喜欢", "不喜欢", "负责", "属于", "导致", "支持", "反对",
        "替代", "先于", "顺序", "关系", "住在", "工作于", "如何", "怎么",
    )
    _time_patterns = (
        r"(?:今天|昨天|前天|明天|现在|目前|曾经|之前|以后|最近|上周|上月|去年)",
        r"\d{4}[年/-]\d{1,2}(?:[月/-]\d{1,2}日?)?",
    )

    def __init__(self, enhancer: AnchorEnhancer | None = None):
        self.enhancer = enhancer

    def parse(self, query: str) -> QueryAnchor:
        query = re.sub(r"\s+", " ", query).strip()
        if not query:
            raise ValueError("query_required")
        base = self._deterministic(query)
        if not self.enhancer:
            return base
        try:
            enhanced = self.enhancer(query)
            if isinstance(enhanced, str):
                enhanced = json.loads(enhanced)
            if not isinstance(enhanced, Mapping):
                return base
            types = tuple(item for item in _tuple_strings(enhanced.get("memory_types") or enhanced.get("types")) if item in MEMORY_TYPES)
            return QueryAnchor(
                query=query,
                intent=str(enhanced.get("intent") or base.intent)[:80],
                entities=_tuple_strings(enhanced.get("entities")) or base.entities,
                relations=_tuple_strings(enhanced.get("relations")) or base.relations,
                time=(str(enhanced["time"]).strip() if enhanced.get("time") else base.time),
                goal=(str(enhanced["goal"]).strip() if enhanced.get("goal") else base.goal),
                memory_types=types or base.memory_types,
                multi_hop=bool(enhanced.get("multi_hop", base.multi_hop)),
                parser="model_enhanced",
            )
        except Exception:
            return base

    def _deterministic(self, query: str) -> QueryAnchor:
        relations = tuple(word for word in self._relation_words if word in query)
        quoted = re.findall(r"[\"“‘']([^\"”’']{1,80})[\"”’']", query)
        identifiers = re.findall(r"\b(?:[A-Z][A-Za-z0-9_-]+|[A-Za-z]+[-_][A-Za-z0-9_-]+|\d{3,})\b", query)
        topic_phrases = re.findall(
            r"(?:^|[，。！？；,.!?;：:])(?:关于|针对)?([\u4e00-\u9fffA-Za-z0-9_-]{2,16}?)(?:应该|怎么|如何|是什么|与|和)",
            query,
        )
        entities = tuple(dict.fromkeys(quoted + identifiers + topic_phrases))
        time_matches = [match.group(0) for pattern in self._time_patterns for match in re.finditer(pattern, query)]
        time_anchor = "、".join(dict.fromkeys(time_matches)) or None

        types: list[str] = []
        if any(word in query for word in ("偏好", "喜欢", "习惯", "边界", "希望")): types.append("preference")
        if any(word in query for word in ("经历", "发生", "那次", "曾经", "之前")): types.append("episodic")
        if any(word in query for word in ("如何", "怎么", "流程", "步骤", "顺序", "做法")): types.append("procedural")
        if any(word in query for word in ("事实", "是什么", "知识", "定义")): types.append("semantic")
        if any(word in query for word in ("当前任务", "此刻", "正在")): types.append("working")

        if any(word in query for word in ("忘记", "删除", "别记")):
            intent = "forget_request"
        elif any(word in query for word in ("纠正", "更正", "不是", "改成")):
            intent = "correction_lookup"
        elif any(word in query for word in ("之前", "曾经", "记得", "说过")):
            intent = "historical_recall"
        else:
            intent = "answer_support"
        multi_hop = any(word in query for word in ("为什么", "如何影响", "有什么关系", "关联", "导致"))
        return QueryAnchor(
            query=query, intent=intent, entities=entities, relations=relations,
            time=time_anchor, goal=query, memory_types=tuple(dict.fromkeys(types)),
            multi_hop=multi_hop,
        )


@dataclass(frozen=True)
class RetrievalHit:
    memory_id: str
    source: str
    rank: int
    payload: Mapping[str, Any] = field(default_factory=dict)


@dataclass
class FusedCandidate:
    memory_id: str
    payload: Mapping[str, Any]
    rrf_score: float = 0.0
    source_ranks: dict[str, int] = field(default_factory=dict)
    matched_anchors: list[str] = field(default_factory=list)
    jury_votes: dict[str, dict[str, Any]] = field(default_factory=dict)
    accepted: bool = False
    rejection_reasons: list[str] = field(default_factory=list)


def reciprocal_rank_fusion(
    rankings: Mapping[str, Sequence[RetrievalHit]], *, k: int = 60,
) -> list[FusedCandidate]:
    """Fuse heterogeneous rankings; raw dense/BM25/etc. scores are never mixed."""
    if k < 1:
        raise ValueError("rrf_k_must_be_positive")
    fused: dict[str, FusedCandidate] = {}
    for source, hits in rankings.items():
        seen: set[str] = set()
        for position, hit in enumerate(hits, 1):
            if not hit.memory_id or hit.memory_id in seen:
                continue
            seen.add(hit.memory_id)
            rank = max(1, int(hit.rank or position))
            candidate = fused.setdefault(hit.memory_id, FusedCandidate(hit.memory_id, hit.payload))
            candidate.rrf_score += 1.0 / (k + rank)
            candidate.source_ranks[source] = rank
            if not candidate.payload and hit.payload:
                candidate.payload = hit.payload
    return sorted(fused.values(), key=lambda item: (-item.rrf_score, item.memory_id))


def bind_candidate(candidate: FusedCandidate, anchor: QueryAnchor) -> list[str]:
    payload = candidate.payload
    text = " ".join(str(payload.get(key, "")) for key in ("title", "content", "entities", "relations", "goal"))
    text_terms = _terms(text)
    matches: list[str] = []
    for entity in anchor.entities:
        if _terms(entity) & text_terms: matches.append(f"entity:{entity}")
    for relation in anchor.relations:
        if relation.lower() in text.lower(): matches.append(f"relation:{relation}")
    memory_type = str(payload.get("memory_type") or payload.get("type") or "")
    if memory_type and memory_type in anchor.memory_types: matches.append(f"type:{memory_type}")
    overlap = anchor.searchable_terms() & text_terms
    if overlap: matches.append("lexical:" + ",".join(sorted(overlap)[:5]))
    if anchor.time and any(term in text for term in _terms(anchor.time)): matches.append(f"time:{anchor.time}")
    candidate.matched_anchors = list(dict.fromkeys(matches))
    if not candidate.matched_anchors:
        candidate.rejection_reasons.append("no_query_anchor_binding")
    return candidate.matched_anchors


@dataclass(frozen=True)
class JuryVote:
    role: str
    approve: bool
    reason: str
    model_used: bool = False


Judge = Callable[[QueryAnchor, FusedCandidate], JuryVote | bool | Mapping[str, Any]]


class RecallJury:
    """Three-role jury. Missing/failing model judges fall back to conservative rules."""

    roles = ("relevance", "temporal_validity", "goal_utility")

    def __init__(self, judges: Mapping[str, Judge] | None = None, *, now: Callable[[], datetime] | None = None):
        self.judges = dict(judges or {})
        self.now = now or (lambda: datetime.now(timezone.utc))

    def deliberate(self, anchor: QueryAnchor, candidate: FusedCandidate) -> tuple[bool, list[JuryVote]]:
        votes: list[JuryVote] = []
        for role in self.roles:
            judge = self.judges.get(role)
            try:
                vote = self._normalize(role, judge(anchor, candidate)) if judge else self._fallback(role, anchor, candidate)
            except Exception:
                vote = self._fallback(role, anchor, candidate, reason_prefix="judge_unavailable;")
            votes.append(vote)
        candidate.jury_votes = {vote.role: asdict(vote) for vote in votes}
        candidate.accepted = sum(vote.approve for vote in votes) >= 2
        if not candidate.accepted:
            candidate.rejection_reasons.extend(vote.reason for vote in votes if not vote.approve)
            candidate.rejection_reasons.append("jury_below_two_of_three")
        return candidate.accepted, votes

    @staticmethod
    def _normalize(role: str, result: JuryVote | bool | Mapping[str, Any]) -> JuryVote:
        if isinstance(result, JuryVote):
            return JuryVote(role, result.approve, result.reason, True)
        if isinstance(result, bool):
            return JuryVote(role, result, "model_vote", True)
        if isinstance(result, Mapping) and isinstance(result.get("approve"), bool):
            return JuryVote(role, result["approve"], str(result.get("reason") or "model_vote"), True)
        raise ValueError("invalid_jury_vote")

    def _fallback(self, role: str, anchor: QueryAnchor, candidate: FusedCandidate, reason_prefix: str = "") -> JuryVote:
        payload = candidate.payload
        if role == "relevance":
            approved = bool(candidate.matched_anchors)
            reason = "anchor_bound" if approved else "no_anchor_binding"
        elif role == "temporal_validity":
            status = str(payload.get("status", "active"))
            historical = anchor.intent == "historical_recall"
            approved = status == "active" or (historical and status in {"superseded", "disabled"})
            now = self.now()
            for key, lower in (("valid_from", True), ("valid_to", False)):
                value = payload.get(key)
                if not value: continue
                try:
                    stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
                    if stamp.tzinfo is None: stamp = stamp.replace(tzinfo=timezone.utc)
                    if (lower and now < stamp) or (not lower and now > stamp and not historical): approved = False
                except ValueError:
                    approved = False
            reason = "temporally_valid" if approved else "inactive_or_outside_validity"
        else:
            approved = bool(candidate.matched_anchors) and bool(
                set(candidate.source_ranks) & {"dense", "bm25", "entity", "temporal", "graph", "synapse"}
            )
            reason = "useful_retrieval_evidence" if approved else "insufficient_goal_utility_evidence"
        return JuryVote(role, approved, reason_prefix + reason, False)


@dataclass(frozen=True)
class SynapseEdge:
    source: str
    target: str
    relation_type: str
    weight: float = .5
    polarity: int = 1
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExpandedSynapse:
    memory_id: str
    parent_memory_id: str
    relation_type: str
    hop: int
    activation: float


class SynapseExpander:
    """Bounded typed spreading activation with mandatory per-edge permission checks."""

    def __init__(
        self, edge_provider: Callable[[Sequence[str]], Iterable[SynapseEdge]],
        permission_filter: Callable[[SynapseEdge], bool], *, decay: float = .65,
        allowed_types: set[str] | None = None,
    ):
        self.edge_provider = edge_provider
        self.permission_filter = permission_filter
        self.decay = min(.95, max(.05, decay))
        self.allowed_types = allowed_types or SYNAPSE_TYPES

    def expand(self, seed_ids: Sequence[str], *, max_hops: int = 2, min_activation: float = .05, max_nodes: int = 100) -> list[ExpandedSynapse]:
        max_hops = min(3, max(2, max_hops))
        max_nodes = min(500, max(1, max_nodes))
        seeds = tuple(dict.fromkeys(item for item in seed_ids if item))
        visited = set(seeds); frontier = {item: 1.0 for item in seeds}; results: list[ExpandedSynapse] = []
        for hop in range(1, max_hops + 1):
            next_frontier: dict[str, float] = {}
            for edge in self.edge_provider(tuple(frontier)):
                if edge.source not in frontier or edge.target in visited:
                    continue
                if edge.relation_type not in self.allowed_types or not self.permission_filter(edge):
                    continue
                activation = frontier[edge.source] * max(0.0, min(1.0, edge.weight)) * self.decay
                if edge.polarity < 0 or activation < min_activation:
                    continue
                results.append(ExpandedSynapse(edge.target, edge.source, edge.relation_type, hop, activation))
                next_frontier[edge.target] = max(next_frontier.get(edge.target, 0.0), activation)
                visited.add(edge.target)
                if len(results) >= max_nodes:
                    return sorted(results, key=lambda item: (-item.activation, item.hop, item.memory_id))
            frontier = next_frontier
            if not frontier: break
        return sorted(results, key=lambda item: (-item.activation, item.hop, item.memory_id))


class AnchoredRecallRuntime:
    """Orchestrates fusion, mandatory anchoring, jury gating and explainable trace."""

    SOURCES = ("dense", "bm25", "core", "temporal", "entity", "graph", "synapse")

    def __init__(self, parser: QueryAnchorParser | None = None, jury: RecallJury | None = None):
        self.parser = parser or QueryAnchorParser(); self.jury = jury or RecallJury()

    def recall(self, query: str, rankings: Mapping[str, Sequence[RetrievalHit]], *, limit: int = 8, rrf_k: int = 60) -> tuple[list[FusedCandidate], dict[str, Any]]:
        unknown = set(rankings) - set(self.SOURCES)
        if unknown: raise ValueError("unknown_retrieval_sources:" + ",".join(sorted(unknown)))
        anchor = self.parser.parse(query)
        fused = reciprocal_rank_fusion(rankings, k=rrf_k)
        accepted: list[FusedCandidate] = []
        for candidate in fused:
            bind_candidate(candidate, anchor)
            if not candidate.matched_anchors:
                continue
            if self.jury.deliberate(anchor, candidate)[0]: accepted.append(candidate)
        accepted = accepted[:max(1, limit)]
        trace = {
            "query_anchor": asdict(anchor),
            "fusion": {"method": "rrf", "k": rrf_k, "sources": {name: len(hits) for name, hits in rankings.items()}},
            "accepted_memory_ids": [item.memory_id for item in accepted],
            "candidates": [{
                "memory_id": item.memory_id, "rrf_score": item.rrf_score,
                "source_ranks": item.source_ranks, "matched_anchors": item.matched_anchors,
                "jury_votes": item.jury_votes, "accepted": item.accepted,
                "rejection_reasons": list(dict.fromkeys(item.rejection_reasons)),
            } for item in fused],
        }
        return accepted, trace
