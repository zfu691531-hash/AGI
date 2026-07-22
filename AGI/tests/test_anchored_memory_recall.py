from datetime import datetime, timezone

from AGI.memory.recall_runtime import (
    AnchoredRecallRuntime,
    QueryAnchorParser,
    RecallJury,
    RetrievalHit,
    SynapseEdge,
    SynapseExpander,
    reciprocal_rank_fusion,
)


def hit(memory_id, source, rank, content, **payload):
    return RetrievalHit(memory_id, source, rank, {"content": content, "status": "active", **payload})


def test_anchor_parser_has_deterministic_fields_and_survives_enhancer_failure():
    parser = QueryAnchorParser(enhancer=lambda _query: (_ for _ in ()).throw(RuntimeError("offline")))
    anchor = parser.parse("我之前说过，设计方案应该按什么顺序给我讲？")

    assert anchor.intent == "historical_recall"
    assert anchor.time == "之前"
    assert "顺序" in anchor.relations
    assert "procedural" in anchor.memory_types
    assert anchor.goal
    assert anchor.parser == "deterministic"


def test_model_enhancement_cannot_introduce_unknown_memory_types():
    parser = QueryAnchorParser(lambda _query: {
        "intent": "preference_lookup", "entities": ["设计方案"],
        "relations": ["讲解顺序"], "time": "current", "goal": "遵守沟通偏好",
        "types": ["preference", "malicious"], "multi_hop": False,
    })

    anchor = parser.parse("方案怎么讲")

    assert anchor.memory_types == ("preference",)
    assert anchor.parser == "model_enhanced"


def test_rrf_fuses_ranks_not_incomparable_raw_scores():
    rankings = {
        "dense": [hit("m1", "dense", 1, "a"), hit("m2", "dense", 2, "b")],
        "bm25": [hit("m2", "bm25", 1, "b"), hit("m1", "bm25", 20, "a")],
    }

    fused = reciprocal_rank_fusion(rankings)

    assert fused[0].memory_id == "m2"
    assert fused[0].source_ranks == {"dense": 2, "bm25": 1}
    assert 0 < fused[0].rrf_score < 1


def test_runtime_rejects_unanchored_core_memory_and_explains_it():
    runtime = AnchoredRecallRuntime()
    rankings = {
        "core": [hit("important-but-unrelated", "core", 1, "用户的生日是五月一日", memory_type="semantic")],
        "bm25": [hit("preference", "bm25", 1, "用户希望设计方案先讲用户能力，再讲技术架构", memory_type="preference")],
    }

    accepted, trace = runtime.recall("设计方案应该按什么顺序讲？", rankings)

    assert [item.memory_id for item in accepted] == ["preference"]
    rejected = next(item for item in trace["candidates"] if item["memory_id"] == "important-but-unrelated")
    assert rejected["rejection_reasons"] == ["no_query_anchor_binding"]
    assert trace["fusion"]["method"] == "rrf"
    assert trace["query_anchor"]["relations"] == ("顺序", "如何") or "顺序" in trace["query_anchor"]["relations"]


def test_three_role_jury_requires_two_votes_and_records_reasons():
    judges = {
        "relevance": lambda *_: {"approve": True, "reason": "direct answer"},
        "temporal_validity": lambda *_: {"approve": False, "reason": "expired"},
        "goal_utility": lambda *_: {"approve": False, "reason": "not useful"},
    }
    runtime = AnchoredRecallRuntime(jury=RecallJury(judges))

    accepted, trace = runtime.recall("我偏好什么回答风格？", {
        "dense": [hit("m1", "dense", 1, "用户偏好简洁回答", memory_type="preference")],
    })

    assert accepted == []
    candidate = trace["candidates"][0]
    assert set(candidate["jury_votes"]) == {"relevance", "temporal_validity", "goal_utility"}
    assert "jury_below_two_of_three" in candidate["rejection_reasons"]


def test_judge_exception_uses_conservative_fallback():
    def broken(*_args):
        raise RuntimeError("model offline")

    runtime = AnchoredRecallRuntime(jury=RecallJury({"relevance": broken}))
    accepted, trace = runtime.recall("用户偏好简洁回答吗？", {
        "bm25": [hit("m1", "bm25", 1, "用户偏好简洁回答", memory_type="preference")],
    })

    assert [item.memory_id for item in accepted] == ["m1"]
    vote = trace["candidates"][0]["jury_votes"]["relevance"]
    assert vote["model_used"] is False
    assert vote["reason"].startswith("judge_unavailable;")


def test_temporal_fallback_rejects_expired_current_fact_but_allows_history():
    jury = RecallJury(now=lambda: datetime(2026, 7, 22, tzinfo=timezone.utc))
    current = QueryAnchorParser().parse("现在住在哪里？")
    historical = QueryAnchorParser().parse("之前住在哪里？")
    candidate = reciprocal_rank_fusion({"temporal": [hit(
        "old-home", "temporal", 1, "之前住在上海", valid_to="2025-01-01T00:00:00Z",
    )]})[0]
    candidate.matched_anchors = ["lexical:住在"]

    assert jury.deliberate(current, candidate)[1][1].approve is False
    assert jury.deliberate(historical, candidate)[1][1].approve is True


def test_synapse_expansion_is_typed_permission_filtered_decayed_and_bounded():
    edges = {
        "seed": [
            SynapseEdge("seed", "allowed", "supports", 1.0),
            SynapseEdge("seed", "private", "supports", 1.0, metadata={"permitted": False}),
            SynapseEdge("seed", "noise", "unknown", 1.0),
        ],
        "allowed": [SynapseEdge("allowed", "second", "causes", .5)],
        "second": [SynapseEdge("second", "third", "supports", 1.0)],
        "third": [SynapseEdge("third", "unbounded", "supports", 1.0)],
    }
    expander = SynapseExpander(
        lambda frontier: [edge for node in frontier for edge in edges.get(node, [])],
        lambda edge: edge.metadata.get("permitted", True), decay=.5,
    )

    expanded = expander.expand(["seed"], max_hops=99)

    assert {item.memory_id for item in expanded} == {"allowed", "second", "third"}
    by_id = {item.memory_id: item for item in expanded}
    assert by_id["allowed"].activation == .5
    assert by_id["second"].activation == .125
    assert by_id["third"].hop == 3
    assert "private" not in by_id and "unbounded" not in by_id


def test_unknown_retrieval_source_is_rejected_to_keep_trace_contract_explicit():
    runtime = AnchoredRecallRuntime()
    try:
        runtime.recall("query", {"mystery": []})
    except ValueError as exc:
        assert "unknown_retrieval_sources:mystery" in str(exc)
    else:
        raise AssertionError("unknown source must not silently bypass the recall contract")
