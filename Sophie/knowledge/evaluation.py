import json
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from Sophie.knowledge.retrieval import KnowledgeRetriever


@dataclass(frozen=True)
class RetrievalEvalCase:
    query: str
    expected_sections: tuple[str, ...]


@dataclass(frozen=True)
class RetrievalEvalMetrics:
    case_count: int
    top1_accuracy: float
    recall_at_k: float
    mean_reciprocal_rank: float
    latency_ms_p50: float
    latency_ms_p95: float
    degraded_rate: float


def load_eval_cases(path: str | Path) -> list[RetrievalEvalCase]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return [RetrievalEvalCase(
        query=item["query"],
        expected_sections=tuple(item["expected_sections"]),
    ) for item in payload]


def evaluate_retriever(
    retriever: KnowledgeRetriever,
    user_id: str,
    knowledge_base_ids: tuple[str, ...],
    cases: Iterable[RetrievalEvalCase],
    top_k: int = 3,
) -> RetrievalEvalMetrics:
    values = list(cases)
    if not values:
        raise ValueError("evaluation_cases_required")
    latencies: list[float] = []
    top1 = recall = degraded = 0
    reciprocal_ranks: list[float] = []
    for case in values:
        started = time.perf_counter()
        result = retriever.retrieve_for_bases(user_id, knowledge_base_ids, case.query, top_k=top_k)
        latencies.append((time.perf_counter() - started) * 1000)
        ranks = [
            rank for rank, citation in enumerate(result.citations, start=1)
            if any(expected in (citation.section_path or "") for expected in case.expected_sections)
        ]
        first_rank = min(ranks) if ranks else None
        top1 += int(first_rank == 1)
        recall += int(first_rank is not None)
        reciprocal_ranks.append(1.0 / first_rank if first_rank else 0.0)
        degraded += int(result.degraded)
    ordered = sorted(latencies)
    p95_index = max(0, min(len(ordered) - 1, int(len(ordered) * 0.95) - 1))
    count = len(values)
    return RetrievalEvalMetrics(
        case_count=count,
        top1_accuracy=top1 / count,
        recall_at_k=recall / count,
        mean_reciprocal_rank=statistics.mean(reciprocal_ranks),
        latency_ms_p50=statistics.median(latencies),
        latency_ms_p95=ordered[p95_index],
        degraded_rate=degraded / count,
    )
