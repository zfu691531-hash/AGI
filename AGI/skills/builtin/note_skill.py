import re

from AGI.services.note_service import AGINoteService
from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult


class NotesSkill(BaseSkill):
    name = "notes"
    display_name = "笔记"
    description = "把用户明确要求保存的内容沉淀为笔记。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("保存为笔记", "记成笔记", "做成笔记")

    def __init__(self, note_service: AGINoteService = None):
        self.note_service = note_service or AGINoteService()

    def run(self, context: SkillContext) -> SkillResult:
        content = self._extract_content(context.user_input)
        if not content:
            return SkillResult(
                skill_name=self.name,
                title="笔记",
                content="没有识别到要保存的笔记内容。请使用“保存为笔记：...”并提供内容。",
                success=False,
            )
        note = self.note_service.create_note(
            user_id=context.user_id,
            session_uuid=context.session_uuid,
            title=content[:40],
            content=content,
            source_type="skill",
            metadata={"source": "notes_skill"},
        )
        return SkillResult(
            skill_name=self.name,
            title="笔记",
            content=f"已保存笔记：{note.get('title')}",
            data={"note": note},
        )

    @staticmethod
    def _extract_content(text: str) -> str:
        match = re.search(r"(?:保存为笔记|记成笔记|做成笔记)[:：]\s*(.+)", text or "", re.S)
        return match.group(1).strip() if match else ""
