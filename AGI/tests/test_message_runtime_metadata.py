import json
import unittest
from unittest.mock import Mock, patch

from AGI.models.db.message import AGIMessage
from AGI.services.chat_service import AGIChatService
from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from Sophie.desktop.contracts import ProcessingRoute, RequestKind, RouteDecision


class MessageRuntimeMetadataTest(unittest.TestCase):
    def build_message(self, metadata_json=None):
        return AGIMessage(
            message_uuid="m1",
            session_uuid="s1",
            user_id="u1",
            role="assistant",
            content="完成",
            metadata_json=metadata_json,
        )

    def test_public_dict_decodes_runtime_and_hides_raw_json(self):
        runtime = {"route": "cloud_search", "sources": [{"url": "https://example.com"}]}
        data = self.build_message(json.dumps(runtime)).to_public_dict()

        self.assertEqual(data["runtime"], runtime)
        self.assertNotIn("metadata_json", data)

    def test_public_dict_tolerates_invalid_runtime_json(self):
        data = self.build_message("not-json").to_public_dict()

        self.assertIsNone(data["runtime"])
        self.assertNotIn("metadata_json", data)

    def test_save_message_serializes_runtime_metadata(self):
        runtime = {"route": "local_tool", "provider": "macos", "sources": []}
        with patch.object(AGIMessage, "save", return_value=1) as save:
            message = AGIChatService._save_message(
                "s1", "u1", "assistant", "完成", runtime=runtime,
            )

        save.assert_called_once_with()
        self.assertEqual(json.loads(message.metadata_json), runtime)

    def test_runtime_candidates_use_one_user_scoped_indexable_query(self):
        db = Mock()
        db.execute.return_value = []
        with (
            patch.object(AGIMessage, "_ensure_table_exists"),
            patch.object(AGIMessage, "get_db_connection", return_value=db),
            patch.object(AGIMessage, "get_table_name_with_db", return_value="agi_messages"),
        ):
            rows = AGIMessage.list_runtime_candidates(user_id="u1", session_uuid="s1")

        self.assertEqual(rows, [])
        db.execute.assert_called_once()
        sql, params = db.execute.call_args.args
        self.assertIn("user_id = %s", sql)
        self.assertIn("role = %s", sql)
        self.assertIn("session_uuid = %s", sql)
        self.assertIn("ORDER BY created_at DESC", sql)
        self.assertEqual(params, ("u1", "assistant", "s1"))
        self.assertIn("KEY `idx_user_created` (`user_id`, `created_at`)", AGIMessage.create_table_sql)

    def test_registry_trace_records_snapshot_and_actual_component_ids(self):
        snapshot = RegistrySnapshot(snapshot_id="snap-1", components=(
            RegistryComponentDraft(component_id="prompt-1", component_type="prompt", origin="user", name="P", config={"content": "x"}),
        ), component_versions={"prompt-1": "version-7"})
        self.assertEqual(
            AGIChatService._registry_trace(snapshot),
            {"snapshot_id": "snap-1", "component_versions": {"prompt-1": "version-7"}, "prompt_versions": {"prompt-1": "version-7"}},
        )

    def test_registry_user_prompt_is_injected_and_replaces_matching_system_prompt(self):
        snapshot = RegistrySnapshot(snapshot_id="snap-1", components=(
            RegistryComponentDraft(component_id="system", component_type="prompt", origin="system", name="System", config={"content": "system text", "scope": {"route": "chat"}}),
            RegistryComponentDraft(component_id="user", component_type="prompt", origin="user", name="User", config={"content": "user text", "scope": {"route": "chat"}}),
        ))
        decision = RouteDecision(kind=RequestKind.CHAT, route=ProcessingRoute.CLOUD_FAST, safe_text="hello")

        messages = AGIChatService._apply_registry_prompts(
            [{"role": "user", "content": "hello"}], snapshot, decision, provider="ollama", model="qwen",
        )

        self.assertEqual(messages[0], {"role": "system", "content": "user text"})
        self.assertNotIn("system text", [item["content"] for item in messages])
        self.assertEqual(
            AGIChatService._registry_trace(snapshot, prompt_ids=("user",))["prompt_versions"],
            {"user": "code-default"},
        )


if __name__ == "__main__":
    unittest.main()
