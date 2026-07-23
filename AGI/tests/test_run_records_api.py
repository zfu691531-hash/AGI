import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.dependencies import get_sophie_local_user_id
from AGI.api.router import router


class RunRecordsApiTest(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_sophie_local_user_id] = lambda: "u1"
        self.client = TestClient(app)

    def test_list_returns_the_paged_run_record_envelope(self):
        page = {
            "items": [{"message_uuid": "m1", "runtime": {"route": "local_tool"}}],
            "total": 1,
            "summary": {"total": 1, "success": 1, "failed": 0, "pending_confirmation": 0, "attention": 0},
            "evaluation": {"total": 1, "success_rate": 1.0, "average_duration_ms": 200},
            "facets": {"routes": ["local_tool"], "route_stats": [{"route": "local_tool", "count": 1}]},
        }
        with patch("AGI.api.router.RunRecordService.list_records", return_value=page) as list_records:
            response = self.client.get("/agi/runs?status=success&steps=false&q=weather&sort=duration_desc&limit=10")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["total"], 1)
        self.assertEqual(response.json()["data"]["items"][0]["message_uuid"], "m1")
        self.assertEqual(response.json()["data"]["summary"]["success"], 1)
        self.assertEqual(response.json()["data"]["evaluation"]["success_rate"], 1.0)
        self.assertEqual(response.json()["data"]["facets"]["routes"], ["local_tool"])
        self.assertEqual(list_records.call_args.kwargs["query"], "weather")
        self.assertEqual(list_records.call_args.kwargs["sort"], "duration_desc")

    def test_detail_returns_404_when_the_record_is_not_visible(self):
        with patch("AGI.api.router.RunRecordService.get_record", return_value=None):
            response = self.client.get("/agi/runs/not-visible")

        self.assertEqual(response.status_code, 404)

    def test_list_rejects_unknown_status(self):
        response = self.client.get("/agi/runs?status=unknown")

        self.assertEqual(response.status_code, 422)

    def test_list_accepts_pending_confirmation_status(self):
        with patch("AGI.api.router.RunRecordService.list_records", return_value={"items": [], "total": 0, "summary": {}, "evaluation": {}, "facets": {}}) as list_records:
            response = self.client.get("/agi/runs?status=pending_confirmation&attention=true")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list_records.call_args.kwargs["status"], "pending_confirmation")
        self.assertTrue(list_records.call_args.kwargs["attention"])

    def test_list_rejects_unknown_sort(self):
        response = self.client.get("/agi/runs?sort=slowest")

        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
