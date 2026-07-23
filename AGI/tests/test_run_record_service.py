import json
import unittest
from datetime import datetime

from AGI.models.db.message import AGIMessage
from AGI.services.run_record_service import RunRecordService


def message(message_uuid, user_id, role, runtime, *, status="success", session_uuid="s1", message_id=None, created_at=None, duration_ms=None):
    return AGIMessage(
        id=message_id,
        message_uuid=message_uuid,
        user_id=user_id,
        session_uuid=session_uuid,
        role=role,
        content=f"结果 {message_uuid}",
        status=status,
        duration_ms=duration_ms,
        created_at=created_at,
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

        page = service.list_records(
            "u1", status=None, attention=None, route=None, source=None, steps=None,
            session_uuid=None, query=None, sort="newest", limit=30, offset=0,
        )

        self.assertEqual([item["message_uuid"] for item in page["items"]], ["a"])
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["summary"], {
            "total": 1, "success": 1, "failed": 0, "pending_confirmation": 0, "attention": 0,
        })
        self.assertEqual(page["facets"]["routes"], ["cloud_search"])
        self.assertNotIn("metadata_json", page["items"][0])

    def test_list_records_filters_on_persisted_status_route_sources_and_steps(self):
        rows = [
            message("a", "u1", "assistant", {"route": "cloud_search", "sources": [{"url": "https://example.com"}], "steps": []}),
            message("b", "u1", "assistant", {"route": "local_tool", "sources": [], "steps": [{"skill_name": "weather"}]}, status="failed"),
        ]
        service = RunRecordService(message_reader=lambda **_kwargs: rows)

        page = service.list_records(
            "u1", status="failed", attention=None, route="local_tool", source=False, steps=True,
            session_uuid=None, query=None, sort="attention", limit=1, offset=0,
        )

        self.assertEqual(page["total"], 1)
        self.assertEqual(page["items"][0]["message_uuid"], "b")

    def test_list_records_searches_trace_fields_and_prioritizes_attention(self):
        rows = [
            message("new-success", "u1", "assistant", {"route": "cloud_fast", "sources": [], "steps": []}, created_at=datetime(2026, 1, 3)),
            message("pending", "u1", "assistant", {"route": "mcp_tool", "sources": [], "steps": []}, status="pending_confirmation", created_at=datetime(2026, 1, 2)),
            message("failed", "u1", "assistant", {
                "route": "local_tool", "sources": [], "steps": [{"skill_name": "weather", "error_msg": "provider timeout"}],
            }, status="failed", created_at=datetime(2026, 1, 1), duration_ms=900),
        ]
        service = RunRecordService(message_reader=lambda **_kwargs: rows)

        attention_page = service.list_records(
            "u1", status=None, attention=None, route=None, source=None, steps=None,
            session_uuid=None, query=None, sort="attention", limit=30, offset=0,
        )
        search_page = service.list_records(
            "u1", status=None, attention=True, route=None, source=None, steps=None,
            session_uuid=None, query="PROVIDER TIMEOUT", sort="duration_desc", limit=30, offset=0,
        )

        self.assertEqual([item["message_uuid"] for item in attention_page["items"]], ["pending", "failed", "new-success"])
        self.assertEqual(search_page["total"], 1)
        self.assertEqual(search_page["items"][0]["message_uuid"], "failed")
        self.assertEqual(attention_page["summary"]["attention"], 2)
        self.assertEqual(attention_page["facets"]["routes"], ["cloud_fast", "local_tool", "mcp_tool"])

    def test_get_record_rejects_message_from_another_user(self):
        row = message("foreign", "u2", "assistant", {"route": "local_tool", "sources": [], "steps": []})
        service = RunRecordService(message_reader=lambda **_kwargs: row)

        self.assertIsNone(service.get_record("u1", "foreign"))

    def test_get_record_attaches_the_preceding_user_request(self):
        run = message("answer", "u1", "assistant", {"route": "cloud_fast", "sources": [], "steps": []}, message_id=12)
        request = message("question", "u1", "user", None, message_id=11)
        request.content = "请总结这份文档"
        service = RunRecordService(
            message_reader=lambda **_kwargs: run,
            request_reader=lambda **_kwargs: request,
        )

        record = service.get_record("u1", "answer")

        self.assertEqual(record["request"]["message_uuid"], "question")
        self.assertEqual(record["request"]["content"], "请总结这份文档")


if __name__ == "__main__":
    unittest.main()
