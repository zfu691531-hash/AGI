import json
import unittest

from AGI.models.db.message import AGIMessage
from AGI.services.run_record_service import RunRecordService


def message(message_uuid, user_id, role, runtime, *, status="success", session_uuid="s1"):
    return AGIMessage(
        message_uuid=message_uuid,
        user_id=user_id,
        session_uuid=session_uuid,
        role=role,
        content=f"结果 {message_uuid}",
        status=status,
        metadata_json=json.dumps(runtime) if runtime is not None else None,
    )


class RunRecordServiceTest(unittest.TestCase):
    def test_list_records_exposes_only_current_users_assistant_messages_with_runtime(self):
        rows = [
            message("a", "u1", "assistant", {"route": "cloud_search", "sources": [{"url": "https://example.com"}], "steps": []}),
            message("b", "u1", "assistant", None),
            message("c", "u2", "assistant", {"route": "local_tool", "sources": [], "steps": []}),
            message("d", "u1", "user", {"route": "local_tool"}),
        ]
        service = RunRecordService(message_reader=lambda **_kwargs: rows)

        items, total = service.list_records(
            "u1", status=None, route=None, source=None, steps=None,
            session_uuid=None, limit=30, offset=0,
        )

        self.assertEqual([item["message_uuid"] for item in items], ["a"])
        self.assertEqual(total, 1)
        self.assertNotIn("metadata_json", items[0])

    def test_list_records_filters_on_persisted_status_route_sources_and_steps(self):
        rows = [
            message("a", "u1", "assistant", {"route": "cloud_search", "sources": [{"url": "https://example.com"}], "steps": []}),
            message("b", "u1", "assistant", {"route": "local_tool", "sources": [], "steps": [{"skill_name": "weather"}]}, status="failed"),
        ]
        service = RunRecordService(message_reader=lambda **_kwargs: rows)

        items, total = service.list_records(
            "u1", status="failed", route="local_tool", source=False, steps=True,
            session_uuid=None, limit=1, offset=0,
        )

        self.assertEqual(total, 1)
        self.assertEqual(items[0]["message_uuid"], "b")

    def test_get_record_rejects_message_from_another_user(self):
        row = message("foreign", "u2", "assistant", {"route": "local_tool", "sources": [], "steps": []})
        service = RunRecordService(message_reader=lambda **_kwargs: row)

        self.assertIsNone(service.get_record("u1", "foreign"))


if __name__ == "__main__":
    unittest.main()
