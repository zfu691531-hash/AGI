from pathlib import Path
from types import SimpleNamespace

import pytest

from Sophie.knowledge.evaluation import RetrievalEvalCase, evaluate_retriever, load_eval_cases


def test_chinese_rag_seed_set_has_broad_coverage():
    path = Path(__file__).parent / "fixtures" / "rag_eval_zh.jsonl"
    cases = load_eval_cases(path)
    assert len(cases) == 40
    assert len({case.expected_sections[0] for case in cases}) == 20


def test_evaluation_reports_recall_mrr_latency_and_degradation():
    class Retriever:
        def retrieve_for_bases(self, user_id, knowledge_base_ids, query, top_k):
            sections = {
                "命中第一名": ["目标", "其他"],
                "命中第二名": ["其他", "目标"],
                "未命中": ["其他"],
            }[query]
            return SimpleNamespace(
                citations=tuple(SimpleNamespace(section_path=value) for value in sections),
                degraded=query == "未命中",
            )

    cases = [RetrievalEvalCase(query, ("目标",)) for query in ("命中第一名", "命中第二名", "未命中")]
    metrics = evaluate_retriever(Retriever(), "user", ("kb",), cases, top_k=3)
    assert metrics.case_count == 3
    assert metrics.top1_accuracy == pytest.approx(1 / 3)
    assert metrics.recall_at_k == pytest.approx(2 / 3)
    assert metrics.mean_reciprocal_rank == pytest.approx(0.5)
    assert metrics.degraded_rate == pytest.approx(1 / 3)
    assert metrics.latency_ms_p95 >= 0
