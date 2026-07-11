import json
import unittest
from datetime import datetime

from AGI.models.db.skill import AGISkillRun
from AGI.skills.core.base import SkillResult, SkillSource


class SkillTraceModelTest(unittest.TestCase):
    def test_skill_run_serializes_json_fields(self):
        run = AGISkillRun(
            user_id="u1",
            session_uuid="s1",
            message_uuid="m1",
            skill_name="news",
            trigger_source="rule",
            risk_level="low",
            input_json=json.dumps({"query": "AI"}, ensure_ascii=False),
            output_json=json.dumps({"answer": "ok"}, ensure_ascii=False),
            sources_json=json.dumps([SkillSource(title="T", url="https://example.com").to_dict()], ensure_ascii=False),
            status="success",
            duration_ms=12,
        )

        data = run.to_public_dict()

        self.assertEqual(data["skill_name"], "news")
        self.assertEqual(data["input"]["query"], "AI")
        self.assertEqual(data["output"]["answer"], "ok")
        self.assertEqual(data["sources"][0]["url"], "https://example.com")

    def test_skill_result_to_dict_is_json_safe(self):
        result = SkillResult(
            skill_name="document_qa",
            title="文档问答",
            content="ok",
            data={"created_at": datetime(2026, 7, 6, 0, 26)},
        )

        json.dumps(result.to_dict(), ensure_ascii=False)
        self.assertEqual(result.to_dict()["data"]["created_at"], "2026-07-06 00:26:00")


if __name__ == "__main__":
    unittest.main()
