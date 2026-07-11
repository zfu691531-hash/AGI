import unittest

from AGI.skills.core.base import SkillContext, SkillResult
from AGI.skills.core.executor import SkillExecutor
from AGI.skills.core.registry import SkillRegistry


class TraceStore:
    def __init__(self):
        self.records = []

    def record(self, record):
        self.records.append(record)


class SuccessSkill:
    name = "success"
    display_name = "Success"
    description = "Successful skill"
    risk_level = "low"
    enabled = True
    trigger_keywords = ("success",)

    def run(self, context):
        return SkillResult(
            skill_name=self.name,
            title="Successful Result",
            content=f"handled {context.user_input}",
            sources=[],
        )


class FailingSkill:
    name = "failing"
    display_name = "Failing"
    description = "Failing skill"
    risk_level = "low"
    enabled = True
    trigger_keywords = ("fail",)

    def run(self, context):
        raise RuntimeError("provider exploded")


class SkillExecutorTest(unittest.TestCase):
    def test_executes_skill_and_records_success_trace(self):
        registry = SkillRegistry()
        registry.register(SuccessSkill())
        trace_store = TraceStore()
        executor = SkillExecutor(registry=registry, trace_store=trace_store)

        results = executor.execute(
            ["success"],
            SkillContext(user_id="u1", session_uuid="s1", user_input="hello"),
        )

        self.assertEqual(results[0].content, "handled hello")
        self.assertEqual(trace_store.records[0].skill_name, "success")
        self.assertEqual(trace_store.records[0].status, "success")

    def test_converts_skill_failure_to_failed_result_and_trace(self):
        registry = SkillRegistry()
        registry.register(FailingSkill())
        trace_store = TraceStore()
        executor = SkillExecutor(registry=registry, trace_store=trace_store)

        results = executor.execute(
            ["failing"],
            SkillContext(user_id="u1", session_uuid="s1", user_input="hello"),
        )

        self.assertEqual(results[0].skill_name, "failing")
        self.assertFalse(results[0].success)
        self.assertIn("暂时不可用", results[0].content)
        self.assertEqual(trace_store.records[0].status, "failed")
        self.assertIn("provider exploded", trace_store.records[0].error_msg)


if __name__ == "__main__":
    unittest.main()
