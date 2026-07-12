import re

from AGI.services.task_service import AGITaskService
from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult


class TaskSkill(BaseSkill):
    name = "task"
    display_name = "待办"
    description = "从用户输入中提取轻量待办并保存。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("待办", "todo")

    def __init__(self, task_service: AGITaskService = None):
        self.task_service = task_service or AGITaskService()

    def run(self, context: SkillContext) -> SkillResult:
        title = self._extract_title(context.user_input)
        if not title:
            return SkillResult(
                skill_name=self.name,
                title="待办",
                content="没有识别到明确的待办内容。请使用“待办：...”或“帮我记一个待办：...”。",
                success=False,
            )

        task = self.task_service.create_suggestion(
            user_id=context.user_id,
            session_uuid=context.session_uuid,
            title=title,
            source_text=context.user_input,
            source_message_uuid=context.message_uuid,
        )
        return SkillResult(
            skill_name=self.name,
            title="待办建议",
            content=f"我建议把“{task.get('title')}”加入任务；请先确认。",
            data={"task_suggestion": {key: task.get(key) for key in ("task_uuid", "title", "status", "next_step")}},
        )

    @staticmethod
    def _extract_title(text: str) -> str:
        cleaned = (text or "").strip()
        patterns = [
            r"(?:帮我)?记一个待办[:：]\s*(.+)",
            r"待办[:：]\s*(.+)",
            r"todo[:：]\s*(.+)",
            r"任务[:：]\s*(.+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, cleaned, re.I | re.S)
            if match:
                return match.group(1).strip()
        return ""
