import unittest
from types import SimpleNamespace
from unittest.mock import patch

from AGI.skills.core.base import SkillResult, SkillSource
from Sophie.context.assembler import SophieContextAssembler
from Sophie.context.schemas import ContextKind
from Sophie.desktop.contracts import ProcessingRoute
from Sophie.desktop.router import SophieRequestRouter
from AGI.services.chat_service import AGIChatService


class ContextAssemblerTest(unittest.TestCase):
    def test_plain_chat_does_not_read_memory(self):
        reader = unittest.mock.Mock()
        assembler = SophieContextAssembler(memory_reader=reader)

        pack = assembler.assemble(user_id="u1", session_uuid="s1", query="你好", skill_results=[])

        self.assertFalse(pack.memory_needed)
        self.assertEqual(pack.items, ())
        reader.assert_not_called()

    def test_memory_request_recalls_rows_and_uses_redacted_cloud_path(self):
        row = SimpleNamespace(
            user_id="u1",
            memory_uuid="m1",
            memory_type="preference",
            title="回答偏好",
            content="用户喜欢简短中文回答。",
            source_id="msg1",
            session_uuid="s1",
            importance=0.9,
            superseded_by=None,
        )
        assembler = SophieContextAssembler(memory_reader=lambda **_: [row])

        pack = assembler.assemble(
            user_id="u1", session_uuid="s1", query="按照我的偏好回答", skill_results=[]
        )
        decision = AGIChatService._decision_for_context(SophieRequestRouter().route("按照我的偏好回答"), pack)

        self.assertTrue(pack.memory_needed)
        self.assertEqual(pack.items[0].kind, ContextKind.MEMORY)
        self.assertFalse(pack.requires_local_model)
        self.assertEqual(decision.route, ProcessingRoute.CLOUD_FAST)
        self.assertIn("用户喜欢简短中文回答", assembler.compile(pack, for_cloud=True))

    @patch("Sophie.context.assembler.CognitiveMemoryService")
    def test_default_reader_uses_authoritative_cognitive_memory_only(self, memory_service):
        canonical = SimpleNamespace(
            memory_id="cognitive-1", user_id="u1", memory_type="preference",
            title="回答偏好", content="用户偏好简洁中文", importance=.9,
            status="active", source_message_id="message-1",
        )
        memory_service.return_value.authorized_memories.return_value = {"cognitive-1": canonical}

        pack = SophieContextAssembler().assemble(
            user_id="u1", session_uuid="s1", query="按照我的回答偏好处理", skill_results=[]
        )

        memory_service.return_value.authorized_memories.assert_called_once_with("u1", None)
        self.assertEqual([item.item_id for item in pack.items], ["cognitive-1"])

    @patch("Sophie.context.assembler.CognitiveMemoryService")
    def test_authoritative_reader_excludes_deleted_memory(self, memory_service):
        deleted = SimpleNamespace(
            memory_id="deleted-1", user_id="u1", memory_type="preference",
            title="旧偏好", content="回答偏好英文", importance=1.0, status="deleted",
        )
        memory_service.return_value.authorized_memories.return_value = {"deleted-1": deleted}

        pack = SophieContextAssembler().assemble(
            user_id="u1", session_uuid="s1", query="按照我的回答偏好处理", skill_results=[]
        )

        self.assertEqual(pack.items, ())

    def test_broad_conversation_words_do_not_trigger_memory(self):
        reader = unittest.mock.Mock()
        assembler = SophieContextAssembler(memory_reader=reader)

        for query in ("继续写代码", "更正这个错字", "我喜欢这个方案", "记住这个临时数字"):
            pack = assembler.assemble(user_id="u1", session_uuid="s1", query=query, skill_results=[])
            self.assertFalse(pack.memory_needed, query)
        reader.assert_not_called()

    def test_recall_filters_other_users_and_below_threshold_rows(self):
        rows = [
            SimpleNamespace(user_id="u2", memory_uuid="foreign", title="回答偏好", content="偏好英文", importance=1.0),
            SimpleNamespace(user_id="u1", memory_uuid="low-score", title="回答", content="无关内容", importance=0.1),
            SimpleNamespace(user_id="u1", memory_uuid="irrelevant", title="旅行", content="喜欢杭州", importance=1.0),
        ]
        reader = unittest.mock.Mock(return_value=rows)
        assembler = SophieContextAssembler(memory_reader=reader)

        pack = assembler.assemble(
            user_id="u1", session_uuid="s1", query="按照我的回答偏好处理", skill_results=[]
        )

        reader.assert_called_once_with(user_id="u1", limit=100, order_by="updated_at", order="DESC")
        self.assertTrue(pack.memory_needed)
        self.assertEqual(pack.items, ())
        self.assertFalse(pack.requires_local_model)

    def test_model_context_has_no_internal_item_labels_or_private_identifiers(self):
        row = SimpleNamespace(
            user_id="u1", memory_uuid="private-memory-id", memory_type="preference",
            title="回答偏好", content="回答偏好是简短中文", source_id="private-source-id",
            session_uuid="s1", importance=0.9, superseded_by=None,
        )
        assembler = SophieContextAssembler(memory_reader=lambda **_: [row])

        compiled = assembler.compile(assembler.assemble(
            user_id="u1", session_uuid="s1", query="按照我的回答偏好处理", skill_results=[]
        ), for_cloud=False)

        self.assertNotIn("SOPHIE_CONTEXT", compiled)
        self.assertNotIn("CONTEXT_ITEM", compiled)
        self.assertNotIn("private-memory-id", compiled)
        self.assertNotIn("private-source-id", compiled)

    def test_uploaded_document_uses_cloud_after_local_redaction(self):
        assembler = SophieContextAssembler(memory_reader=lambda **_: [])
        result = SkillResult(
            skill_name="document_qa",
            title="文档问答",
            content="私人项目的结论。password: document-secret",
            sources=[SkillSource(title="private.md #chunk-1", source_type="document")],
        )

        pack = assembler.assemble(
            user_id="u1", session_uuid="s1", query="根据文档回答", skill_results=[result]
        )

        self.assertTrue(pack.knowledge_needed)
        self.assertFalse(pack.requires_local_model)
        cloud_context = assembler.compile(pack, for_cloud=True)
        self.assertIn("私人项目的结论", cloud_context)
        self.assertNotIn("document-secret", cloud_context)
        self.assertIn("[密码_1]", cloud_context)

    def test_memory_preference_request_does_not_enable_knowledge_retrieval(self):
        assembler = SophieContextAssembler(memory_reader=lambda **_: [])

        pack = assembler.assemble(
            user_id="u1",
            session_uuid="s1",
            query="请根据我的偏好先给结论",
            skill_results=[],
        )

        self.assertTrue(pack.memory_needed)
        self.assertFalse(pack.knowledge_needed)

    def test_public_news_context_can_be_compiled_for_cloud_and_redacted(self):
        assembler = SophieContextAssembler(memory_reader=lambda **_: [])
        result = SkillResult(
            skill_name="news_research",
            title="新闻",
            content="公开消息，联系 token: super-secret",
            sources=[SkillSource(title="News", url="https://example.com/news", source_type="news")],
        )

        pack = assembler.assemble(
            user_id="u1", session_uuid="s1", query="最新新闻", skill_results=[result]
        )
        cloud_context = assembler.compile(pack, for_cloud=True)

        self.assertFalse(pack.requires_local_model)
        self.assertIn("https://example.com/news", cloud_context)
        self.assertNotIn("super-secret", cloud_context)
        self.assertIn("[Token_1]", cloud_context)

    def test_trace_never_contains_context_content(self):
        assembler = SophieContextAssembler(memory_reader=lambda **_: [])
        pack = assembler.assemble(
            user_id="u1",
            session_uuid="s1",
            query="根据文档回答",
            skill_results=[SkillResult(
                skill_name="document_qa",
                title="文档问答",
                content="不可进入日志的私人正文",
                sources=[SkillSource(title="private.md", source_type="document")],
            )],
        )

        self.assertNotIn("不可进入日志", str(pack.trace_dict()))

    def test_cloud_message_sanitizes_sensitive_data_in_history(self):
        decision = SophieRequestRouter().route("普通问题")
        messages = [
            {"role": "user", "content": "password: secret-value"},
            {"role": "assistant", "content": "继续"},
        ]

        prepared = AGIChatService._prepare_cloud_messages(messages, decision)

        self.assertNotIn("secret-value", str(prepared))
        self.assertIn("[密码_1]", str(prepared))

    def test_local_context_selects_ollama_provider(self):
        decision = SophieRequestRouter().route("普通问题")
        decision = decision.__class__(**{**decision.__dict__, "route": ProcessingRoute.LOCAL_MODEL})

        with patch("AGI.services.chat_service.create_chat_provider", side_effect=lambda name, model=None: (name, model)):
            primary, fallback = AGIChatService._providers_for_decision(decision)

        self.assertEqual(primary, ("local", "qwen3:8b"))
        self.assertIsNone(fallback)


if __name__ == "__main__":
    unittest.main()
