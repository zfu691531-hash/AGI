"""Regression tests for the read-only AGIMemoryItem compatibility boundary."""

from unittest.mock import MagicMock, patch

from AGI.services.memory_service import AGIMemoryService


def test_legacy_writer_becomes_pending_cognitive_proposal():
    service = AGIMemoryService(redis_store=object(), enable_long_memory=False)
    with (
        patch("AGI.services.memory_service.AGIMemoryItem.find_by", return_value=[]),
        patch(
            "AGI.services.memory_service.AGIMemorySessionScope.find_one_by",
            return_value=None,
        ),
        patch.object(service.cognitive_memory, "propose", return_value=object()) as propose,
    ):
        result = service.create_memory("u1", "s1", "fact", "title", "content", source_id="message-1")

    assert result is not None
    propose.assert_called_once_with(
        "u1", None, "content", source_message_id="message-1",
        title="title", memory_type="fact", level=1, confidence=.75,
    )


def test_explicit_remember_uses_proposal_adapter_not_legacy_item():
    service = AGIMemoryService(redis_store=object(), enable_long_memory=False)
    user_message = type("Message", (), {"content": "请记住我偏好简短回答", "message_uuid": "message-2"})()
    assistant_message = type("Message", (), {"content": "好的"})()
    with patch.object(service, "create_memory") as create_memory:
        service.promote_with_extraction("u1", "s1", user_message, assistant_message)

    create_memory.assert_called_once()
    assert create_memory.call_args.kwargs["source_type"] == "explicit_user_memory"


def test_legacy_service_never_constructs_or_recalls_legacy_vector_store():
    redis_store = MagicMock()
    service = AGIMemoryService(redis_store=redis_store, enable_long_memory=True)
    session = type("Session", (), {"session_uuid": "s1", "summary": ""})()
    with patch.object(redis_store, "get_recent_messages", return_value=[]), patch(
        "AGI.services.memory_service.AGIMessage.recent_by_session", return_value=[]
    ):
        _messages, recalled = service.build_messages("u1", session, "测试", include_long_memory=True)

    assert service.vector_service is None
    assert recalled == []
