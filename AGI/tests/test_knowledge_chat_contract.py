from AGI.services.chat_service import AGIChatService
from AGI.models.schemas import ChatRequest
from Sophie.knowledge.schemas import KnowledgeAuthorizationSummary, KnowledgeCitation, RetrievalResult


def result():
    return RetrievalResult(query="问题", citations=(KnowledgeCitation(
        citation_id="K1", knowledge_base_id="kb", document_id="doc", document_revision=3,
        index_version=4, chunk_id="chunk", filename="资料.pdf", content="依据",
        page_number=8, score=0.92,
    ),))


def test_knowledge_sources_are_internal_and_versioned():
    source = AGIChatService._knowledge_sources(result())[0]
    assert source["url"] is None
    assert source["source_type"] == "knowledge_document"
    assert source["metadata"]["document_revision"] == 3
    assert source["metadata"]["index_version"] == 4


def test_only_actual_knowledge_citations_are_exposed_as_answer_sources():
    sources = AGIChatService._knowledge_sources(result())
    assert AGIChatService._validated_cited_sources("没有引用", sources) == []
    assert AGIChatService._validated_cited_sources("依据如下 [K1]", sources) == sources


def test_knowledge_context_is_inserted_before_current_user_request():
    messages = [{"role": "system", "content": "safe"}, {"role": "user", "content": "问题"}]
    applied = AGIChatService._apply_knowledge_context(messages, result())
    assert [item["role"] for item in applied] == ["system", "system", "user"]
    assert "[K1]" in applied[1]["content"]


def test_bound_knowledge_is_not_retrieved_for_non_knowledge_turn(monkeypatch):
    service = AGIChatService()
    authorization = KnowledgeAuthorizationSummary(agent_id="agent-a")
    calls = []
    monkeypatch.setattr(
        service.agent_knowledge_runtime,
        "resolve_authorization",
        lambda user_id, agent_id: authorization,
    )
    monkeypatch.setattr(
        service.agent_knowledge_runtime,
        "retrieve",
        lambda *args: calls.append(args),
    )

    gated = service._retrieve_knowledge(
        "user-a",
        ChatRequest(message="请记住我偏好先给结论", agent_id="agent-a"),
        enabled=False,
    )

    assert calls == []
    assert gated.citations == ()
    assert gated.authorization is authorization
