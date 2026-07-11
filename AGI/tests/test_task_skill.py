import unittest

from AGI.skills.builtin.task_skill import TaskSkill
from AGI.skills.core.base import SkillContext


class FakeTaskService:
    def __init__(self):
        self.created = []

    def create_task(self, user_id, title, session_uuid=None, source_text=None):
        item = {
            "task_uuid": "t1",
            "user_id": user_id,
            "title": title,
            "session_uuid": session_uuid,
            "source_text": source_text,
            "status": "open",
        }
        self.created.append(item)
        return item


class TaskSkillTest(unittest.TestCase):
    def test_extracts_and_saves_todo(self):
        service = FakeTaskService()
        skill = TaskSkill(task_service=service)

        result = skill.run(
            SkillContext(user_id="u1", session_uuid="s1", user_input="帮我记一个待办：明天整理 AI 新闻")
        )

        self.assertTrue(result.success)
        self.assertIn("明天整理 AI 新闻", result.content)
        self.assertEqual(service.created[0]["title"], "明天整理 AI 新闻")

    def test_returns_failed_result_without_task_text(self):
        result = TaskSkill(task_service=FakeTaskService()).run(
            SkillContext(user_id="u1", session_uuid="s1", user_input="待办")
        )

        self.assertFalse(result.success)
        self.assertIn("没有识别到", result.content)


if __name__ == "__main__":
    unittest.main()
