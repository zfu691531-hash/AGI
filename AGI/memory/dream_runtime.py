"""Evidence-bound offline replay planning.

This module is deliberately persistence-free.  It decides which memories may
be replayed together and which typed links are justified; the neural runtime
remains responsible for storing the resulting trace and synapses.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from itertools import combinations
from typing import Iterable, Mapping, Sequence


SYNAPSE_TYPE_WHITELIST = frozenset({
    "SUPPORTS", "CONTRADICTS", "SUPERSEDES", "CAUSES", "PRECEDES",
    "ABSTRACTS", "PROCEDURE_RESULT", "CO_ACTIVATED",
})


def normalize_synapse_type(value: str) -> str:
    normalized = str(value or "").strip().upper().replace("-", "_")
    if normalized == "COACTIVATED":
        normalized = "CO_ACTIVATED"
    return normalized

_STOP_TERMS = {
    "用户", "记忆", "一个", "这个", "那个", "以及", "可以", "应该", "需要",
    "进行", "相关", "内容", "示例", "目前", "现在", "之前", "以后",
}


def _terms(text: str) -> set[str]:
    text = (text or "").lower()
    terms = set(re.findall(r"[a-z0-9_.-]{3,}", text))
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        if 2 <= len(run) <= 12:
            terms.add(run)
        terms.update(run[index:index + 2] for index in range(max(0, len(run) - 1)))
    return {term for term in terms if term not in _STOP_TERMS}


def _entities(memory) -> set[str]:
    raw = getattr(memory, "entities", None) or getattr(memory, "entities_json", None)
    if isinstance(raw, str):
        # Entity metadata is optional in phase one; a plain delimited string is
        # useful without treating every capitalized/content token as an entity.
        return {item.strip().lower() for item in re.split(r"[,，;；|]", raw) if item.strip()}
    if isinstance(raw, (list, tuple, set)):
        return {str(item).strip().lower() for item in raw if str(item).strip()}
    return set()


@dataclass(frozen=True)
class DreamEdge:
    source_memory_id: str
    target_memory_id: str
    relation_type: str
    polarity: int
    confidence: float
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class DreamCluster:
    cluster_id: str
    memory_ids: tuple[str, ...]
    evidence: tuple[str, ...]


class DreamRuntime:
    """Build local replay clusters without global pairwise coactivation."""

    def plan(
        self,
        memories: Sequence,
        *,
        existing_relations: Iterable[Mapping] = (),
        permission_filter=None,
    ) -> dict:
        permitted = [memory for memory in memories if permission_filter is None or permission_filter(memory)]
        by_id = {memory.memory_id: memory for memory in permitted}
        relation_map: dict[frozenset[str], list[str]] = {}
        for relation in existing_relations:
            source = str(relation.get("source") or relation.get("source_memory_id") or "")
            target = str(relation.get("target") or relation.get("target_memory_id") or "")
            kind = normalize_synapse_type(relation.get("relation_type") or "")
            if source in by_id and target in by_id and source != target and kind in SYNAPSE_TYPE_WHITELIST:
                relation_map.setdefault(frozenset((source, target)), []).append(kind)

        parent = {memory_id: memory_id for memory_id in by_id}

        def find(item):
            while parent[item] != item:
                parent[item] = parent[parent[item]]
                item = parent[item]
            return item

        def union(left, right):
            left_root, right_root = find(left), find(right)
            if left_root != right_root:
                parent[right_root] = left_root

        pair_evidence: dict[frozenset[str], tuple[str, ...]] = {}
        for left, right in combinations(permitted, 2):
            evidence = self._pair_evidence(left, right, relation_map)
            if evidence:
                key = frozenset((left.memory_id, right.memory_id))
                pair_evidence[key] = evidence
                union(left.memory_id, right.memory_id)

        grouped: dict[str, list[str]] = {}
        for memory_id in by_id:
            grouped.setdefault(find(memory_id), []).append(memory_id)
        clusters: list[DreamCluster] = []
        for index, ids in enumerate(grouped.values(), 1):
            if len(ids) < 2:
                continue
            evidence = sorted({reason for pair, reasons in pair_evidence.items() if pair <= set(ids) for reason in reasons})
            clusters.append(DreamCluster(f"cluster-{index}", tuple(sorted(ids)), tuple(evidence)))

        edges: list[DreamEdge] = []
        for pair, evidence in pair_evidence.items():
            left_id, right_id = sorted(pair)
            relation_type, polarity = self._relation_type(by_id[left_id], by_id[right_id], relation_map.get(pair, []))
            edges.append(DreamEdge(left_id, right_id, relation_type, polarity, .72, evidence))

        isolated = sorted(set(by_id) - {memory_id for cluster in clusters for memory_id in cluster.memory_ids})
        return {
            "clusters": [asdict(cluster) for cluster in clusters],
            "edges": [asdict(edge) for edge in edges],
            "isolated_memory_ids": isolated,
            "trace": {
                "input_count": len(memories), "permitted_count": len(permitted),
                "cluster_count": len(clusters), "proposed_edge_count": len(edges),
                "prevented_all_pairs": max(0, len(permitted) * (len(permitted) - 1) // 2 - len(edges)),
                "policy": "evidence_bound_local_clusters",
            },
        }

    @staticmethod
    def _pair_evidence(left, right, relation_map) -> tuple[str, ...]:
        evidence: list[str] = []
        pair = frozenset((left.memory_id, right.memory_id))
        existing = set(relation_map.get(pair, ()))
        # A historical CO_ACTIVATED edge is only an observation that two items
        # happened to be recalled together.  It must not bootstrap itself into
        # permanent dream evidence (especially for legacy all-pairs data).
        semantic_existing = existing - {"CO_ACTIVATED"}
        if semantic_existing:
            evidence.append("existing_relation:" + ",".join(sorted(semantic_existing)))
        shared_entities = _entities(left) & _entities(right)
        if shared_entities:
            evidence.append("shared_entities:" + ",".join(sorted(shared_entities)[:4]))
        left_title = re.sub(r"\s+", "", str(getattr(left, "title", "") or "").lower())
        right_title = re.sub(r"\s+", "", str(getattr(right, "title", "") or "").lower())
        if len(left_title) >= 4 and left_title == right_title:
            evidence.append("same_normalized_title")
        shared_terms = _terms(f"{getattr(left, 'title', '')} {getattr(left, 'content', '')}") & _terms(
            f"{getattr(right, 'title', '')} {getattr(right, 'content', '')}"
        )
        # Lexical overlap may explain an already anchored pair, but cannot be
        # the anchor by itself: Chinese n-grams such as “整理/通过/工作” are too
        # easy to share accidentally and previously recreated giant clusters.
        if evidence and len(shared_terms) >= 2:
            evidence.append("shared_terms:" + ",".join(sorted(shared_terms)[:5]))
        if "CO_ACTIVATED" in existing and evidence:
            evidence.append("observed_coactivation")
        return tuple(evidence)

    @staticmethod
    def _relation_type(left, right, existing: Sequence[str]) -> tuple[str, int]:
        if existing:
            kind = existing[0]
            return kind, -1 if kind == "CONTRADICTS" else 1
        text = f"{getattr(left, 'content', '')} {getattr(right, 'content', '')}"
        if any(term in text for term in ("不是", "不再", "冲突", "相反")):
            return "CONTRADICTS", -1
        if any(term in text for term in ("改为", "更正", "替代", "更新为")):
            return "SUPERSEDES", 1
        if any(term in text for term in ("导致", "因此", "因为")):
            return "CAUSES", 1
        if any(term in text for term in ("之前", "之后", "先于", "随后")):
            return "PRECEDES", 1
        if getattr(left, "memory_type", "") == "procedural" and getattr(right, "memory_type", "") == "procedural":
            return "PROCEDURE_RESULT", 1
        return "CO_ACTIVATED", 1
